import json
import time
import uuid
from datetime import datetime, timedelta
import random
import re


def mutate_payload(url, body):
    """
    Modify payload dynamically to avoid duplicate data during API replay.
    """

    if not body:
        return body

    # Body may arrive as string JSON or already as dict
    if isinstance(body, dict):
        payload = body
    else:
        try:
            payload = json.loads(body)
        except Exception:
            return body

    # -----------------------
    # CREATE GROUP
    # -----------------------
    if "/api/document_management/create_folder" in url:

        # Case 1: name directly in payload
        if "name" in payload:
            payload["name"] = f"{payload['name']}_{int(time.time())}"

        # Case 2: name inside payload["data"] JSON string
        if "data" in payload:
            try:
                inner = payload["data"]
                if isinstance(inner, str):
                    inner_json = json.loads(inner)
                else:
                    inner_json = inner

                if "name" in inner_json:
                    inner_json["name"] = f"{inner_json['name']}_{int(time.time())}"

                payload["data"] = json.dumps(inner_json)

            except Exception:
                pass

    return json.dumps(payload)