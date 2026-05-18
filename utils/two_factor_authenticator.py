import time
import pyotp
import re
import base64
import os
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from playwright.sync_api import Page, expect

TOTP_SECRET = None

# Get absolute path to totp_secret.txt in project root
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOTP_FILE = os.path.join(_PROJECT_ROOT, "totp_secret.txt")

def set_totp_secret(secret: str):
    global TOTP_SECRET
    TOTP_SECRET = secret

    # 🔥 Save to file (overwrite if exists)
    try:
        with open(TOTP_FILE, "w") as f:
            f.write(secret)
        print(f"💾 TOTP_SECRET saved to file: {secret}")
    except Exception as e:
        print(f"⚠️ Failed to save TOTP_SECRET: {e}")


def get_totp_secret():
    global TOTP_SECRET

    # 🔥 If already in memory
    if TOTP_SECRET:
        return TOTP_SECRET

    # 🔥 Try load from file
    try:
        with open(TOTP_FILE, "r") as f:
            secret = f.read().strip()
            if secret:
                TOTP_SECRET = secret
                print(f"📂 Loaded TOTP_SECRET from file: {secret}")
                return secret
    except:
        pass

    return None

# ============================================================
# GMAIL AUTHENTICATOR CODE FETCHER
# ============================================================

def get_verification_code_from_gmail():
    token_file = os.path.join(_PROJECT_ROOT, "token.json")
    creds = Credentials.from_authorized_user_file(token_file)
    service = build("gmail", "v1", credentials=creds)

    # 🔥 Capture current timestamp to avoid old emails
    current_time = int(time.time())
    print("🕒 Tracking emails after current time...")

    timeout_seconds = 60
    poll_interval = 5
    start_time = time.time()

    while time.time() - start_time < timeout_seconds:
        print("⏳ Waiting for verification email...")

        results = service.users().messages().list(
            userId="me",
            q=f'subject:"Verification Code" after:{current_time - 5}',
            maxResults=1
        ).execute()

        messages = results.get("messages", [])

        if messages:
            msg = service.users().messages().get(
                userId="me",
                id=messages[0]["id"],
                format="full"
            ).execute()

            payload = msg["payload"]
            bodies = []

            if "parts" in payload:
                for part in payload["parts"]:
                    body_data = part.get("body", {}).get("data")
                    if body_data:
                        bodies.append(body_data)
            else:
                body_data = payload.get("body", {}).get("data")
                if body_data:
                    bodies.append(body_data)

            decoded_combined = ""

            for data in bodies:
                try:
                    decoded_combined += base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
                except Exception:
                    continue

            match = re.search(r'\b\d{6}\b', decoded_combined)

            if match:
                code = match.group(0)
                print(f"🔐 Extracted verification code: {code}")
                return code

        time.sleep(poll_interval)

    raise Exception("❌ Timeout: Verification email not received within 60 seconds")

# ============================================================
# AUTHENTICATOR APP CODE FETCHER
# ============================================================
def get_dynamic_totp_from_ui(page: Page):
    page.get_by_text("Can't scan? Enter code").click()

    page.wait_for_timeout(5000)
    try:
        # Try to capture manual code under QR
        secret_element = page.locator("text=Enter this code in your authenticator app")
        parent = secret_element.locator("xpath=..")
        # 🔥 More stable selector (avoid grabbing icon text like CONTENT_COPY)
        secret_text = parent.locator("input").first.input_value() if parent.locator("input").count() > 0 else parent.locator("div").first.inner_text()

        # 🔥 Clean and extract only valid Base32 characters
        raw_text = secret_text.strip().upper()

        # Remove unwanted UI text like "CONTENT_COPY"
        cleaned = re.sub(r'[^A-Z2-7]', '', raw_text)

        # 🔥 Remove known bad suffix like CONTENTCOPY if still present
        cleaned = cleaned.replace("CONTENTCOPY", "")

        # 🔥 Ensure valid Base32 length (multiple of 8)
        padding = len(cleaned) % 8
        if padding != 0:
            cleaned = cleaned[:-(padding)]

        dynamic_secret = cleaned

        # 🔥 Update global TOTP_SECRET for reuse
        set_totp_secret(dynamic_secret)
        print(f"🔄 TOTP_SECRET updated for reuse: {TOTP_SECRET}")

        print(f"🔐 Final Secret: {dynamic_secret}")

        if not dynamic_secret:
            raise Exception("Empty TOTP secret")

        totp = pyotp.TOTP(dynamic_secret)
        otp_code = totp.now()

        print(f"🔐 Generated OTP: {otp_code}")
        return otp_code

    except Exception as e:
        raise Exception(f"Failed to generate dynamic TOTP: {str(e)}")    

# ============================================================
# HANDLE 2FA (TOTP)
# ============================================================
def handle_2fa(page: Page):
    global TOTP_SECRET

    page.wait_for_timeout(3000)

    # 🔥 Detect MFA page
    if page.get_by_role("button", name="I don't have access to my authenticator app").is_visible():

        print("🔐 MFA page detected")

        # wait input ready
        page.wait_for_selector('input[placeholder="000000"]', timeout=10000)

        secret = get_totp_secret()

        # 🔥 If no secret in file, fallback to dynamic extraction
        if not secret:
            print("⚠️ TOTP_SECRET not found in file, extracting from UI...")
            otp_code = get_dynamic_totp_from_ui(page)
        else:
            print(f"📂 Using TOTP_SECRET from file: {secret}")
            totp = pyotp.TOTP(secret)
            otp_code = totp.now()

        print(f"🔐 Using OTP: {otp_code}")

        page.get_by_placeholder("000000").fill(otp_code)
        page.get_by_role("button", name="Verify").click()

        return True

    # 🔥 Fallback email
    elif page.get_by_role("button", name="I don't have access to my email").is_visible():

        print("📧 Using email OTP fallback")

        email_code = get_verification_code_from_gmail()

        page.get_by_placeholder("000000").fill(email_code)
        page.get_by_role("button", name="Verify").click()

        expect(page.get_by_text("Authentication successful")).to_be_visible()

        return True

    print("⚠️ No 2FA detected")
    return False