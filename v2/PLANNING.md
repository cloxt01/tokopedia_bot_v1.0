# Product planning and reminders

From the repository root:

```bash
python v2/priority.py v2/plans.example.json
python v2/reminder.py v2/plans.example.json
python -m unittest discover -s v2 -p "test_*.py"
```

Priority 1 is highest, 5 lowest. Ready plans appear first, then sorted by priority. Readiness uses only the manually supplied data. The reminder command lists plans whose scheduled time has passed; it does not send notifications or run continuously. All times require an explicit UTC offset.

This prototype does not connect to Tokopedia, check live inventory, submit orders or guarantee a purchase. Keep personal payment data and cookies out of the repository. Main remains unchanged.
