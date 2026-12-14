// Scenario calculator for the required-revenue model (P17/P20).
// Same formula as src/acb/models/required_revenue.py; tests/test_calculator_js.py checks the two agree.
//
// required(q) = sum over AI capex bought in the last L years of capex x CRF(r, L), / margin
// CRF(r, L)   = r / (1 - (1 + r)^-L)      r = 10-yr Treasury + spread
// AI capex    = max(capex - 2022 average quarter, 0) x AI share   (hyperscalers)
//             = all capex                                         (neoclouds, optional layer)
// leases      = leases not yet commenced x annual payment share x AI share / margin (optional layer,
//               counted from the latest quarter on, "once they start")
// Projection: after the last reported quarter, each company's capex = its last quarter x (1 + g)^(k/4).
// All amounts US$ millions.

export const HYPERSCALERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL"];
export const NEOCLOUDS = ["CRWV", "NBIS"];

export function crf(r, life) {
  return r === 0 ? 1 / life : r / (1 - Math.pow(1 + r, -life));
}

function nextQuarter(q) {
  const y = +q.slice(0, 4), n = +q.slice(5);
  return n === 4 ? `${y + 1}Q1` : `${y}Q${n + 1}`;
}

export function quarterRange(first, last) {
  const out = [first];
  while (out[out.length - 1] !== last) out.push(nextQuarter(out[out.length - 1]));
  return out;
}

// Capex per company per quarter, reported then projected to `to` at annual growth g.
export function capexPath(inputs, g, to) {
  const quarters = to ? quarterRange(inputs.quarters[0], to) : inputs.quarters;
  const nHist = inputs.quarters.length;
  const path = {};
  for (const t of [...HYPERSCALERS, ...NEOCLOUDS]) {
    const hist = inputs.capex_q[t];
    const last = hist[nHist - 1];
    path[t] = quarters.map((_, i) => (i < nHist ? hist[i] : last * Math.pow(1 + g, (i - nHist + 1) / 4)));
  }
  return { quarters, nHist, path };
}

function windowSum(xs, n) {
  const out = new Array(xs.length).fill(0);
  let acc = 0;
  for (let i = 0; i < xs.length; i++) {
    acc += xs[i];
    if (i >= n) acc -= xs[i - n];
    out[i] = acc;
  }
  return out;
}

// Returns one row per quarter with the required revenue (annual, US$M) by layer.
export function required(inputs, p) {
  const { life, spread, margin, ai_share: share } = p;
  const g = p.growth ?? 0;
  const r = inputs.treasury_10y + spread;
  const k = crf(r, life) / margin;
  const n = Math.round(life * 4);
  const { quarters, nHist, path } = capexPath(inputs, g, p.to);
  const hypAI = quarters.map((_, i) =>
    HYPERSCALERS.reduce((s, t) => s + Math.max(path[t][i] - inputs.base_q[t], 0), 0) * share);
  const neo = quarters.map((_, i) => NEOCLOUDS.reduce((s, t) => s + path[t][i], 0));
  const hypLive = windowSum(hypAI, n), neoLive = windowSum(neo, n);
  const L = inputs.leases_not_commenced, pay = inputs.lease_payment_share;
  const hypLease = HYPERSCALERS.reduce((s, t) => s + (L[t] ?? 0), 0) * pay * share;
  const neoLease = NEOCLOUDS.reduce((s, t) => s + (L[t] ?? 0), 0) * pay;
  return quarters.map((q, i) => {
    const hyp = hypLive[i] * k;
    const neoc = p.neoclouds ? neoLive[i] * k : 0;
    const lease = p.leases && i >= nHist - 1 ? (hypLease + (p.neoclouds ? neoLease : 0)) / margin : 0;
    return {
      quarter: q, projected: i >= nHist, ai_capex_q: hypAI[i],
      hyperscalers: hyp, neoclouds: neoc, leases: lease, total: hyp + neoc + lease,
      cloud_ttm: i < nHist ? inputs.comparators.cloud_ttm[i] : null,
      added_since_2022: i < nHist ? inputs.comparators.added_since_2022[i] : null,
    };
  });
}

// Quarter label -> Date at the quarter's end (for charts).
export function quarterEnd(q) {
  const y = +q.slice(0, 4), n = +q.slice(5);
  return new Date(Date.UTC(y, n * 3, 0));
}
