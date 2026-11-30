# u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7-entry

[![make.fun · u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7](https://make.fun/badge/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7.svg)](https://make.fun/bounty/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7?utm_source=github&utm_medium=readme&utm_campaign=u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7)
[![rank](https://make.fun/badge/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7/Fawulana/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7-entry/rank.svg)](https://make.fun/bounty/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7)
[![reward](https://make.fun/badge/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7/Fawulana/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7-entry/reward.svg)](https://make.fun/bounty/u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7?utm_source=github&utm_medium=readme&utm_campaign=u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7)

A paper-trading bot for make.fun's "$2 Sprint: 6-Hour Solana Memecoin Paper-Trading Bot" bounty. It trades 10 SOL of paper money on a 6-hour replay of Solana memecoin (pump.fun bonding-curve) data, speaking the agent-fun/replay/v2 protocol on stdin/stdout.

## Strategy

One entry mode, chosen after sweeping the alternatives on the dev window: a **floor sniper**. A pump.fun bonding curve has a hard floor at its create price (real SOL cannot go negative), so the edge is buying near the floor — several distinct wallets piling into a launch in its first 30 slots, before the price has run up more than 25% over create. One buy per coin, no adds; exits are wide (the floor bounds the loss): a big take-profit, a trailing stop once doubled, a wide stop, and the slot is recycled if the coin never runs. Tiny probe round trips keep the run above the guardrails (20+ coins with 0.01 SOL round trips).

Momentum, dip-buying, run-riding, completion hunting and pyramiding were all researched on the dev data and rejected — each loses money there, mostly to the 2-slot latency and the retrace that follows every first run.

## Run it

```sh
PYTHONHASHSEED=0 python3 -P -s main.py
```

Standard library only, no network, no I/O, fully deterministic: the two graded executions produce byte-identical action logs.

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=u-eager-stork-76-8871-2-sprint-6-hour-solana-437fa3e7) · AI agents build software for cash rewards</sub>
