"""Start one local paper session, keeping the token off the command line and disk."""
from datetime import datetime, timedelta, timezone
from getpass import getpass, GetPassWarning
from pathlib import Path
import shutil
import subprocess
import sys
import warnings


def main():
    node = shutil.which('node')
    if not node:
        print('Install Node.js 24 LTS from https://nodejs.org/ and reopen the terminal.')
        return 1
    version = subprocess.check_output([node, '-p', 'process.versions.node'], text=True)
    if int(version.split('.')[0]) < 24:
        print('Node.js 24 or newer is required for this launcher.')
        return 1
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if now.weekday() >= 5 or not 420 <= 60*now.hour + now.minute < 915:
        print('Start on a weekday after 07:00 IST, ideally before 09:15. The desk stops at 15:15.')
        return 0
    print('Local NIFTY paper session. Use one runner per day. No real orders.')
    warnings.simplefilter('error', GetPassWarning)
    try:
        token = getpass('Daily INDstocks access token (hidden): ').strip()
    except (GetPassWarning, EOFError):
        print('Use an interactive terminal with a hidden prompt.')
        return 1
    if not token or not token.isascii():
        return 1
    root = Path(__file__).resolve().parents[1]
    with subprocess.Popen([node, 'paper/runner.mjs'], cwd=root, stdin=subprocess.PIPE) as child:
        child.stdin.write((token + '\n').encode('ascii'))
        child.stdin.close()
        del token
        return child.wait()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('Monitoring interrupted. Restart promptly to resume on this machine.')
        sys.exit(130)
