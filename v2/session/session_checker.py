"""Offline session assessment; deliberately makes no marketplace request."""
def inspect_session(cookie_report):
    if cookie_report.get("status") != "READY":
        return {"status": "NOT_READY", "verification": "NOT_PERFORMED",
                "note": "Fix the local cookie file first."}
    return {"status": "COOKIE_FILE_PRESENT", "verification": "UNVERIFIED",
            "note": "A local file cannot prove a remote login is valid. Verify login manually in the official website or app."}
