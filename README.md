# btc-ledger-bot

[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

Entry for the make.fun bounty **BTC Ledger: Trade 3 Assets, Keep the Most BTC**
(`u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4`).

A diversified trend bot trading ETH, SOL and RAY against BTC on 15-minute
candles, starting from 1 BTC of paper money. See `STRATEGY.md` for how it
decides. `main.py` is the entrypoint (Python 3, standard library only,
no network, deterministic).

Practice-window result (kit `grade-local`, dev data 1–4 Dec 2026):
score **1.0594 BTC**, final **1.0859 BTC**, worst drawdown **2.44%**,
4 trades, 0 of 864 decisions rejected.
