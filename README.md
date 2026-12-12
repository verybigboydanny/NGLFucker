# NGLFucker

A multi-threaded Python CLI HTTP dispatcher built with `requests` and `colorama`.

## Features

- **Single-line live counter**: Updates `Sent`, `Err`, elapsed time, and last status in place without flooding terminal output.
- **Auto-stop on HTTP `404`**: Immediately halts active workers and reports the stop reason when a `404` response is encountered.
- **Bounded concurrency**: Reserves slots before sending requests so successful completions do not overshoot the target count.
- **Per-thread session pooling**: Reuses `requests.Session` instances per worker thread with configurable timeouts and interruptible delays.

## Set Up and Use

1. Clone the repository and enter the folder:
   git clone https://github.com/verybigboydanny/NGLFucker.git
   cd NGLFucker

2. Create and activate a virtual environment:
   python3 -m venv venv
   source venv/bin/activate

3. Install dependencies:
   pip install -r requirements.txt

4. Run the CLI:
   python3 cli.py

Enter the target username, message, request count, optional thread count (default `10`), and optional delay in seconds (default `0`). Press `Ctrl + C` at any time to stop early, or let it stop automatically upon reaching the target count or encountering an HTTP `404`.

## Disclaimer

Intended for authorized testing and educational use only. Respect target service terms of service and rate limits.
