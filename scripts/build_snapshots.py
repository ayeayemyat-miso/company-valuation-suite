"""Download showcase companies once and save them as JSON snapshots.

Run from the project root:  python -m scripts.build_snapshots
Snapshots let the live demo work even when Yahoo Finance rate-limits the server.
"""
import time

from valuation.data import fetch_live, save_snapshot

SHOWCASE = {
    "TSLA": ["GM", "F", "TM", "STLA", "RIVN"],
    "AAPL": ["MSFT", "GOOGL", "META", "DELL", "HPQ"],
    "MSFT": ["AAPL", "GOOGL", "ORCL", "ADBE", "CRM"],
    "CRH": ["VMC", "MLM", "HEI.DE", "HOLN.SW", "CX"],
    "RYA.IR": ["EZJ.L", "WIZZ.L", "IAG.L", "LHA.DE", "AF.PA"],
    "KRZ.IR": ["GL9.IR", "IFF", "GIVN.SW", "DSFIR.AS", "TATE.L"],
}

if __name__ == "__main__":
    for ticker, peers in SHOWCASE.items():
        try:
            cd = fetch_live(ticker, peers)
            path = save_snapshot(cd)
            print(f"{ticker:7} {cd.name[:30]:30} {cd.currency}/{cd.financial_currency} "
                  f"years={[y.year for y in cd.history]} missing={cd.missing} -> {path.name}")
        except Exception as e:
            print(f"{ticker:7} FAILED: {e}")
        time.sleep(2)  # be gentle with Yahoo
