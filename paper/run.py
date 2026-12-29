"""Masked local launcher. The default and --paper never load order-submission code."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from getpass import getpass, GetPassWarning
from pathlib import Path
import shutil
import subprocess
import sys
import warnings


def parse_mode(args=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    group = parser.add_mutually_exclusive_group()
    for mode, help_text in [
        ('paper', 'simulate only (default)'),
        ('check', 'read-only account and option funds check'),
        ('status', 'read-only reconciliation of today’s live attempt'),
        ('live', 'review and explicitly confirm one real NIFTY smart order')]:
        group.add_argument('--'+mode, dest='mode', action='store_const', const=mode, help=help_text)
    parser.set_defaults(mode='paper')
    return parser.parse_args(args).mode


def supervised(node, root, mode, token, cap):
    with subprocess.Popen([node, 'paper/live.mjs', '--'+mode], cwd=root,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          encoding='utf-8') as child:
        try:
            child.stdin.write(json.dumps(dict(token=token, cap=cap))+'\n')
            child.stdin.flush()
            del token
            for line in child.stdout:
                if line.startswith('CONFIRM '):
                    print('Type exactly "'+line[8:].strip()+'" within 45 seconds to send a REAL order.')
                    reply = input('Press Enter to decline > ')
                    child.stdin.write(reply+'\n')
                    child.stdin.flush()
                else:
                    print(line, end='', flush=True)
            return child.wait()
        except (EOFError, BrokenPipeError, KeyboardInterrupt):
            child.terminate()
            print('Stopped locally. Verify any open orders and positions directly in INDmoney.')
            return 1


def main():
    mode = parse_mode()
    cap = None
    node = shutil.which('node')
    if not node:
        print('Install Node.js 24 LTS from https://nodejs.org/ and reopen the terminal.')
        return 1
    version = subprocess.check_output([node, '-p', 'process.versions.node'], text=True)
    if int(version.split('.')[0]) < 24:
        print('Node.js 24 or newer is required for this launcher.')
        return 1
    now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    if mode == 'paper' and (now.weekday() >= 5 or not 420 <= 60*now.hour + now.minute < 915):
        print('Start on a weekday after 07:00 IST, ideally before 09:15. The desk stops at 15:15.')
        return 0
    if mode == 'live':
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            print('Real orders require an interactive terminal.')
            return 1
        if now.weekday() not in (0, 2) or not 420 <= 60*now.hour + now.minute < 602:
            print('Start on a trading Monday or Wednesday between 07:00 and 10:01 IST.')
            return 1
        print('LIVE INDstocks. Requires a registered static IP and active NSE derivatives access.')
        print('One long option lot. The full premium and charges are at risk.')
        print('You must supervise the order and manage cancellation and time exit in INDmoney.')
        limit = input('Maximum premium in whole INR, up to 25000 (blank cancels) > ').strip()
        if not limit.isascii() or not limit.isdecimal() or len(limit)>5 or not 1 <= int(limit) <= 25000:
            print('No valid budget. Cancelled.')
            return 1
        cap = int(limit)
    elif mode == 'paper':
        print('Local NIFTY paper session. Use one runner per day. No real orders.')
    else:
        print('Read-only INDstocks check. No order placement.')
    warnings.simplefilter('error', GetPassWarning)
    try:
        token = getpass('Daily INDstocks access token (hidden): ').strip()
    except (GetPassWarning, EOFError):
        print('Use an interactive terminal with a hidden prompt.')
        return 1
    if not token or not token.isascii():
        return 1
    root = Path(__file__).resolve().parents[1]
    if mode != 'paper':
        return supervised(node, root, mode, token, cap)
    with subprocess.Popen([node, 'paper/runner.mjs'], cwd=root, stdin=subprocess.PIPE) as child:
        child.stdin.write((token + '\n').encode('ascii'))
        child.stdin.close()
        del token
        return child.wait()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (EOFError, KeyboardInterrupt):
        print('Monitoring interrupted. Restart promptly to resume on this machine.')
        sys.exit(130)
