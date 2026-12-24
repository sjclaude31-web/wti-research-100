"""Download the public price data used in research/ (futures: pysystemtrade; spot: datasets/oil-prices)."""
import os, requests
H = os.path.dirname(os.path.abspath(__file__)); os.makedirs(os.path.join(H, "pst"), exist_ok=True)
B = "https://raw.githubusercontent.com/pst-group/pysystemtrade/master/data/futures/multiple_prices_csv/"
F = {f"pst/{k}.csv": B + k + ".csv" for k in ("CRUDE_W_mini", "CRUDE_W", "HEATOIL", "GASOILINE", "GASOIL", "GAS_US_mini", "SP500")}
F["wti_spot.csv"] = "https://raw.githubusercontent.com/datasets/oil-prices/main/data/wti-daily.csv"
for f, u in F.items():
    r = requests.get(u, timeout=60); r.raise_for_status(); open(os.path.join(H, f), "wb").write(r.content); print(f, len(r.content))
