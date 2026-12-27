"""Optional aggregate-only review packet. No automatic transmission."""


def packet(reports):
    lines = ['# Research review for ChatGPT', '',
             'Review the results below as a skeptical quantitative researcher. Identify failures, small samples, selection bias and costs that erase apparent gains. Compare trade frequency as well as total return. Propose one falsifiable next test with a predeclared rejection criterion. Do not infer future prices, generate orders or change the risk budget. Treat generated prices as software tests only.',
             '', 'The six methods share observations. The first compares a delayed 15-minute opening-range breakout. Continuation requires an unusual move and alignment with a volume or time average. Reversal takes its opposite. Gap fade is independent. Ridge estimates both outcomes from previous days and can skip. Guarded requires additional prior evidence. Estimates use rolling data. The confidence intervals are descriptive 10-session block bootstraps, with no correction for testing multiple methods.',
             '', 'Price series are proxies. Costs are assumptions per side. Results exclude interest on cash and do not model exchange fills, margin, option premiums or contract rolls.']
    for market,r in reports.items():
        lines.extend(['',f"## {market} / {r['days'][0]} to {r['days'][-1]}",'',
                      f"{len(r['days'])} test days, {r['training']} earlier days, {r['cost']} bp per side, {r['risk']} bp risk budget.",
                      '', '| Method | Trades | Wins | Net | Max drawdown | Mean daily bp, 95% interval |',
                      '|---|---:|---:|---:|---:|---:|'])
        for name,m in r['metrics'].items():
            win = 'n/a' if not m['n'] else f"{m['win']:.2f}%"
            ci = 'n/a' if not m['ci'] else ' to '.join(f'{x:.3f}' for x in m['ci'])
            lines.append(f"| {name} | {m['n']} | {win} | {m['net']:.2f}% | {m['dd']:.2f}% | {ci} |")
    return '\n'.join(lines)+'\n'
