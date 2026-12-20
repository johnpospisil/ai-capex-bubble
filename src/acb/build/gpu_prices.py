"""S1: GPU rental list prices over time, read from archived copies of three GPU clouds' public price pages.

Input: data/raw/wayback/<page>/<timestamp>.html (acb.ingest.gpu_prices), one snapshot a month.
Output: data/reference/gpu_rental_prices.csv: provider x GPU x month, on-demand list price per GPU-hour,
with the text it was read from (`quote`) and the archive URL (`source_url`) that shows the page as it was.

What is read, per provider (on-demand, list price, US$ per GPU-hour):
- Lambda: the 8-GPU instance row (H100 SXM, A100 SXM 80 GB, B200, H200). Until Oct 2024 the page priced the
  whole 8-GPU machine, so the price is divided by 8; from Nov 2024 it prices per GPU.
- CoreWeave: from 2025 an 8-GPU node price ("NVIDIA HGX H100 8 80 ... $49.24"), divided by the GPU count.
  Aug 2022-Dec 2024 the page priced a la carte: a GPU component ("HGX H100 ... $4.76") plus $0.01 per vCPU and
  $0.005 per GB of RAM. The 2025 node gives each GPU 16 vCPUs and 256 GB, so those are added (H100:
  $4.76 + $0.16 + $1.28 = $6.20, against $6.16 for the 2025 node): the series compares like with like.
- RunPod: the Secure Cloud (data-centre) on-demand price of a 1-GPU pod. Jul 2025-Jun 2026 the page drew its
  prices with JavaScript, so the archive kept no numbers for those months.

These are list prices for capacity rented by the hour: the marginal market. Most AI capacity is sold on
multi-year contracts at lower prices that are not public, so the series shows direction, not the average
price paid.
"""
from __future__ import annotations

import html
import re

import pandas as pd

from acb.config import REFERENCE
from acb.ingest.gpu_prices import CACHE, PAGES, archive_url

GPUS = ("A100 80GB", "H100 SXM", "H200", "B200")


def page_text(raw: str) -> str:
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    s = re.sub(r"<[^>]+>", " ", s)
    return html.unescape(re.sub(r"\s+", " ", s)).replace("‍", "")


def _row(gpu, price, quote, note=""):
    return dict(gpu=gpu, usd_per_gpu_hour=round(price, 4), quote=quote.strip(), note=note)


# ---------------------------------------------------------------- Lambda
LAMBDA_ROW = re.compile(
    r"(?P<tier>On-demand |On Demand |Reserved )?(?:(?P<n>\d)x )?NVIDIA (?P<model>(?:HGX )?(?:H100 SXM|A100 SXM4?|A100|"
    r"B200 SXM6|B200|H200 SXM|H200))(?: New)? (?P<vram>\d+) ?GB [^$]{0,60}?\$(?P<p>[\d,]+\.\d\d)"
    r"(?P<unit> / GPU / hr| / hr)?")


def _lambda_gpu(model: str, vram: str) -> str | None:
    m = model.replace("HGX ", "")
    if m.startswith("H100 SXM"):
        return "H100 SXM"
    if m.startswith("A100") and vram == "80":
        return "A100 80GB"
    if m.startswith("B200"):
        return "B200"
    if m.startswith("H200"):
        return "H200"
    return None


def lambda_prices(t: str) -> list[dict]:
    """8-GPU on-demand rows; node prices (before the PRICE/GPU/HR column) divided by the GPU count."""
    out, seen = [], set()
    per_gpu_page = "PRICE/GPU/HR" in t
    for m in LAMBDA_ROW.finditer(t):
        if m["tier"] and m["tier"].startswith("Reserved"):
            continue
        gpu = _lambda_gpu(m["model"], m["vram"])
        n = int(m["n"]) if m["n"] else 8  # rows without a count are the default 8x tab
        if gpu is None or gpu in seen or n != 8:
            continue
        p = float(m["p"].replace(",", ""))
        per_gpu = bool(m["unit"] and "GPU" in m["unit"]) or (per_gpu_page and not m["unit"])
        out.append(_row(gpu, p if per_gpu else p / n, m.group(0),
                        "per GPU-hour as listed" if per_gpu else "8-GPU machine price ÷ 8"))
        seen.add(gpu)
    return out


# ---------------------------------------------------------------- CoreWeave
CW_NODE = re.compile(r"NVIDIA (?P<model>HGX H100|HGX H200|HGX B200|B200|H100|H200|A100)(?: SXM)? (?P<n>\d) "
                     r"(?P<vram>\d+) \d+ [\d,]+ [\d.]+ \$(?P<p>[\d,]+\.\d\d)")
CW_GPU = re.compile(r"(?P<model>NVIDIA HGX H100|HGX H100|A100 80GB NVLINK|A100 80GB SXM|H200)(?: SXM)? (?P<vram>\d+) "
                    r"(?P<cpu>\d+) (?P<ram>\d+) \$(?P<p>\d+\.\d\d)")


CW_VCPU, CW_RAM_GB = 16, 256  # per GPU in CoreWeave's 8-GPU nodes (128 vCPUs, 2,048 GB RAM)


def coreweave_prices(t: str) -> list[dict]:
    out, seen = [], set()
    for m in CW_NODE.finditer(t):
        model = m["model"].replace("HGX ", "")
        gpu = {"H100": "H100 SXM", "H200": "H200", "B200": "B200", "A100": "A100 80GB"}[model]
        if gpu in seen or (gpu == "A100 80GB" and m["vram"] != "80"):
            continue
        n = int(m["n"])
        out.append(_row(gpu, float(m["p"].replace(",", "")) / n, m.group(0), f"{n}-GPU node price ÷ {n}"))
        seen.add(gpu)
    if out:
        return out
    # Aug 2022-Dec 2024: a la carte. Add the vCPU and RAM that the 2025 node gives each GPU (16 vCPUs, 256 GB),
    # at the page's own unit prices, so the series compares like with like.
    cpu = re.search(r"vCPUs per GPU \( ?\$(\d+\.\d+) ?/hr\)", t)
    ram = re.search(r"RAM \(GB\) per GPU \( ?\$(\d+\.\d+) ?/hr\)", t)
    for m in CW_GPU.finditer(t):
        gpu = "H100 SXM" if "H100" in m["model"] else "H200" if "H200" in m["model"] else "A100 80GB"
        if gpu in seen or not (cpu and ram):
            continue
        c, r = float(cpu[1]), float(ram[1])
        price = float(m["p"]) + CW_VCPU * c + CW_RAM_GB * r
        out.append(_row(gpu, price, f"{m.group(0)} [vCPU ${c}/hr, RAM ${r}/GB/hr]",
                        f"GPU component ${float(m['p']):.2f} + {CW_VCPU} vCPUs x ${c} + {CW_RAM_GB} GB RAM x ${r},"
                        " the 2025 node's resources per GPU"))
        seen.add(gpu)
    return out


# ---------------------------------------------------------------- RunPod
RP_OLD = re.compile(r"(?P<model>H100 80GB SXM5|A100 SXM 80GB|H200 SXM|H200 141GB) [^$]{0,90}?On-Demand (?P<p>\d+\.\d\d)")
RP_NEW = re.compile(r"(?<![A-Za-z0-9])(?P<model>H100 SXM|A100 SXM|H200 SXM|H200|B200) (?P<vram>\d+) ?GB (?:VRAM|HBM3e)"
                    r"[^$]{0,70}?\$ ?(?P<p>\d+\.\d\d) ?/hr")


def runpod_prices(t: str) -> list[dict]:
    out, seen = [], set()
    for rx in (RP_OLD, RP_NEW):
        for m in rx.finditer(t):
            mod = m["model"]
            gpu = ("H100 SXM" if mod.startswith("H100") else "A100 80GB" if mod.startswith("A100")
                   else "H200" if mod.startswith("H200") else "B200")
            p = float(m["p"])
            if gpu in seen or p == 0 or m.group(0).count("VRAM") > 1:  # never take the next card's price
                continue
            out.append(_row(gpu, p, m.group(0), "Secure Cloud, 1 GPU, on-demand"))
            seen.add(gpu)
    return out


EXTRACT = {"Lambda": lambda_prices, "CoreWeave": coreweave_prices, "RunPod": runpod_prices}


def build() -> pd.DataFrame:
    rows = []
    for key, (provider, page) in PAGES.items():
        for f in sorted((CACHE / key).glob("*.html")):
            ts = f.stem
            for r in EXTRACT[provider](page_text(f.read_text(errors="ignore"))):
                rows.append(dict(provider=provider, month=f"{ts[:4]}-{ts[4:6]}", snapshot=pd.Timestamp(ts[:8]).date(),
                                 **r, page=page, source_url=archive_url(key, ts)))
    d = pd.DataFrame(rows).sort_values(["provider", "gpu", "snapshot"])
    d = d.drop_duplicates(["provider", "gpu", "month"], keep="last")  # two pages in one month: the later capture
    d["source_note"] = ("Internet Archive copy of " + d.page + " captured " + d.snapshot.astype(str) + ': "'
                        + d.quote + '"' + " (" + d.note + ")")
    cols = ["provider", "gpu", "month", "snapshot", "usd_per_gpu_hour", "note", "quote", "source_url", "source_note"]
    d = d[cols].reset_index(drop=True)
    d.to_csv(REFERENCE / "gpu_rental_prices.csv", index=False)
    return d


if __name__ == "__main__":
    d = build()
    print(f"{len(d)} prices")
    print(d.pivot_table(index="month", columns=["gpu", "provider"], values="usd_per_gpu_hour").round(2).to_string())
