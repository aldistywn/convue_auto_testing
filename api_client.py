import requests
import json
import curlify


class APIClient:

    def __init__(self):
        self.session = requests.Session()

    def set_headers(self, headers: dict):
        self.session.headers.update(headers)

    def replay_request(self, method, url, headers=None, body=None):

        try:
            response = self.session.request(
                method=method,
                url=url,
                headers=headers,
                data=body,
                timeout=30
            )

            self._log_request_response(response)
            return response

        except requests.exceptions.RequestException as e:
            print(f"\n❌ API REQUEST FAILED: {e}")
            raise

    def _log_request_response(self, response):

        req = response.request

        print("\n" + "=" * 60)
        print("============[API REQUEST REPLAY]============")
        print(f"Method  : {req.method}")
        print(f"URL     : {req.url}")
        print(f"Status  : {response.status_code}")
        print(f"Time    : {response.elapsed.total_seconds()}s")

        print("\n============[API REQUEST BODY]============")

        if req.body:
            try:
                print(json.dumps(json.loads(req.body), indent=4))
            except:
                print(req.body)
        else:
            print("None")

        print("\n============[API RESPONSE BODY]============")

        content_type = response.headers.get("Content-Type", "")

        if "application/json" in content_type:
            try:
                print(json.dumps(response.json(), indent=4))
            except:
                print("Invalid JSON format")
        else:
            print("(Non-JSON response)")
            print(response.text[:500])

        print("=" * 60 + "\n")

    def post(self, url, **kwargs):

        response = self.session.post(url, **kwargs)
        self._log_request_response(response)

        return response