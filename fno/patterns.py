"""Build the paper scanner's fixed reference set and replay paths from verified archives."""
import argparse
import json
from pathlib import Path

from .latest import HASHES
from .learn import HOLDOUT, predict, decide
from .paper import BASKETS, INDEX, SIZE, option_trade
from .prepare import compress_day, spot_at
from .robustness import delay
from .source import BASE, OPT, locked, observations


def path_bp(groups):
    """Nine spot moves in basis points relative to 09:20. Never interpolate a gap."""
    try:
        values = [spot_at(groups[t]) for t in range(560, 601, 5)]
    except (KeyError, ValueError):
        return None
    return [round((v / values[0] - 1) * 10000, 2) for v in values]


def outcome(row, action):
    prices = row['prices']['610']
    if sum(SIZE * (prices[j] + .5) for j, sign in INDEX[action] if sign > 0) > 25000:
        return dict(status='Premium cap')
    trade = option_trade(row, action)
    if trade['status'] == 'UNRESOLVED':
        raise ValueError(f"Unresolved {row['day']} {action}")
    return trade


def build(cache, download=False):
    lock = json.loads((BASE / 'options.lock.json').read_text()) | HASHES
    model = json.loads((BASE / 'report.json').read_text())['options']['model']
    if model['last'] >= HOLDOUT:
        raise ValueError('Invalid training cutoff')
    training, replay = [], {}
    for day, digest in sorted(lock.items()):
        name = day + '.json.gz'
        path = locked(cache, name, OPT + name, digest, download)
        groups, _ = observations(path, morning=True)
        moves = path_bp(groups)
        row = compress_day(day, path)
        if day < HOLDOUT:
            if moves is None or 'skip' in row:
                continue
            # Each basket is considered independently. Include only executable, capped
            # historical simulations and store only the double-slippage net per leg set.
            outcomes = {}
            for action in BASKETS:
                trade = outcome(row, action)
                if trade['status'] == 'CLOSED':
                    outcomes[action] = trade['stress']
            training.append(dict(day=day, moves=moves, outcomes=outcomes))
        else:
            action = None
            late = None
            baskets = {}
            if 'skip' not in row:
                scores = predict(model, row['x'])
                action = decide('ML profit', 'options', row['x'], scores)
                for name, score in scores.items():
                    trade = outcome(row, name)
                    baskets[name] = dict(ev=round(score['ev'], 2), p=round(score['p'], 5),
                        result=trade.get('reason', trade['status']), net=trade.get('net'))
                if action:
                    late = outcome(delay(row), action).get('net')
            # Realized results are joined only after the as-of decision in patterns.mjs.
            replay[day] = dict(moves=moves, action=action, late=late, baskets=baskets)
    return dict(cutoff=HOLDOUT, training=training, replay=replay)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path('out/fno/data'))
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('out/fno/patterns.json'))
    args = parser.parse_args()
    data = build(args.cache, args.download)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False) + '\n')
    print(len(data['training']), 'reference paths,', len(data['replay']), 'replay dates')
