"""S1: GPU rental prices read from archived price pages (layouts copied from real snapshots)."""
import re

import pandas as pd
import pytest

from acb.build import gpu_prices as gp
from acb.config import REFERENCE


def _one(rows, gpu):
    r = [x for x in rows if x["gpu"] == gpu]
    assert len(r) == 1, rows
    return r[0]["usd_per_gpu_hour"]


def test_lambda_machine_price_divided_by_eight():
    t = ("GPUs VRAM per GPU vCPUs RAM Storage Price 1x NVIDIA H100 PCIe New 80 GB 26 200 GiB 1 TiB $1.99 / hr "
         "8x NVIDIA H100 SXM New 80 GB 220 1.8 TB 24.3 TiB $20.72 / hr 8x NVIDIA A100 80 GB 240 1800 GiB 20 TiB $12.00 / hr")
    rows = gp.lambda_prices(t)
    assert _one(rows, "H100 SXM") == pytest.approx(2.59)
    assert _one(rows, "A100 80GB") == pytest.approx(1.50)


def test_lambda_per_gpu_page_and_reserved_rows_skipped():
    t = ("PRICE/GPU/HR* On-demand 8x NVIDIA H100 SXM 80 GB 208 1800 GiB 26 TiB SSD $2.99 / GPU / hr Reserved 8x NVIDIA "
         "H100 SXM 80 GB 208 1800 GiB 22 TiB SSD $1.85 / GPU / hr NVIDIA B200 SXM6 180 GB 208 2900 GiB 22 TiB SSD $6.69")
    rows = gp.lambda_prices(t)
    assert _one(rows, "H100 SXM") == 2.99
    assert _one(rows, "B200") == 6.69


def test_coreweave_node_and_a_la_carte_on_one_basis():
    node = "NVIDIA HGX H100 8 80 128 2,048 61.44 $49.24 NVIDIA HGX H100 On-Demand Price: $49.24 / Hour"
    assert _one(gp.coreweave_prices(node), "H100 SXM") == pytest.approx(6.155)
    old = ("GPU Model VRAM (GB) Max vCPUs per GPU ( $0.01 /hr) Max RAM (GB) per GPU ($0.005/hr) GPU Component Cost "
           "Per Hour NVIDIA HGX H100 80 48 256 $4.76 Reserve Now A100 80GB NVLINK 80 48 256 $2.21")
    rows = gp.coreweave_prices(old)
    assert _one(rows, "H100 SXM") == pytest.approx(4.76 + 16 * 0.01 + 256 * 0.005)  # 6.20
    assert _one(rows, "A100 80GB") == pytest.approx(2.21 + 0.16 + 1.28)


def test_runpod_layouts_and_never_the_next_cards_price():
    old = "H100 80GB SXM5 80 GB VRAM 251 GB RAM 28 vCPU Spot - On-Demand 4.49 1 Month - 3 Month"
    assert _one(gp.runpod_prices(old), "H100 SXM") == 4.49
    mid = "Starting from $ 2.69 /hr H100 SXM 80 GB VRAM 125 GB RAM 16 vCPUs $ 2.99 /hr Secure Cloud $ 2.69 /hr Community"
    assert _one(gp.runpod_prices(mid), "H100 SXM") == 2.99
    gap = "B200 180 GB VRAM 283 GB RAM 28 vCPUs RTX Pro 6000 96 GB VRAM 188 GB RAM 16 vCPUs $ 1.99 /hr"
    assert gp.runpod_prices(gap) == []
    js = "H100 SXM 80 GB VRAM 125 GB RAM 20 vCPUs $ 0 /s"
    assert gp.runpod_prices(js) == []


def test_published_prices_are_quoted_and_cited():
    d = pd.read_csv(REFERENCE / "gpu_rental_prices.csv")
    assert d.source_url.str.startswith("https://web.archive.org/web/").all()
    assert set(d.gpu) <= set(gp.GPUS) and d.usd_per_gpu_hour.between(0.5, 20).all()
    assert not d.duplicated(["provider", "gpu", "month"]).any()
    for r in d.itertuples():  # the figure read is in the quote: per GPU, a machine price ÷ GPUs, or a la carte
        nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*\.\d+", r.quote)]
        if "GPU component" in r.note:
            ok = any(abs(v + 0.16 + 1.28 - r.usd_per_gpu_hour) < 0.006 for v in nums)
        else:
            ok = any(abs(v / n - r.usd_per_gpu_hour) < 0.006 for v in nums for n in (1, 4, 8))
        assert ok, r
