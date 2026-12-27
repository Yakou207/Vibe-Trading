# Contributing

Issues and pull requests are welcome, in Chinese or English.

## Set up and check

```bash
pip install numpy pandas "pytest>=8" "pytest-xdist>=3.6" "ruff>=0.14"
ruff check .
python -m pytest -q -n auto
python scripts/serve_trading_desk.py --demo
```

CI runs the same checks on Python 3.11 and 3.14. They need no network and no API key.

## Add a factor

1. Append a `FactorDefinition` to `FACTORS` in `src/fintech_quant/research/factor_lab.py`, or to
   `ALPHA101` in `alpha101.py`. It may only use data known at that day's close.
2. Give it a Chinese name in `src/fintech_quant/reports/factor_library.py`.
3. Run `python scripts/run_factor_lab.py` on your own data. The results count the new factor as one more
   test, which raises the bar for all of them.

## Add an experiment

1. Add an entry to `src/fintech_quant/reports/experiments.json` with `"status": "planned"`, the question
   and the `pass_rule`. Commit it before you run anything.
2. Run the experiment without changing the rule.
3. Fill in the result and the lesson, whatever they are.

## Add or change a page

Pages share `base.css`, `base.js` and `page.py` in `src/fintech_quant/reports/`. A template holds only
what is specific to it, and a test enforces that.

## Rules that do not bend

- No live trading and no broker connection.
- No tuning on data that has already been used to judge a strategy.
- Never commit API keys, holdings or anything under `data/` and `outputs/`.
