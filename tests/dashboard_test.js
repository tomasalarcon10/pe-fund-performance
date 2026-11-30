// The page's JavaScript must reproduce Python's vintage metrics for both benchmarks.
// Run: BP=<chrome> NODE_PATH=$(npm root -g) node tests/dashboard_test.js
const {chromium} = require("playwright"); const fs = require("fs"), path = require("path");
const root = path.resolve(__dirname, ".."); const M = JSON.parse(fs.readFileSync(path.join(root, "outputs/metrics.json")));
(async () => {
  let html = fs.readFileSync(path.join(root, "dashboard.html"), "utf8");
  if (fs.existsSync("/tmp/plotly.min.js")) html = html.replace(/<script src="https:\/\/cdn\.plot\.ly[^"]+"><\/script>/, () => "<script>" + fs.readFileSync("/tmp/plotly.min.js", "utf8") + "</script>");
  const tmp = path.join(require("os").tmpdir(), "pe_dash.html"); fs.writeFileSync(tmp, html);
  const b = await chromium.launch({executablePath: process.env.BP}); const p = await b.newPage({viewport: {width: 1400, height: 1300}});
  const errs = []; p.on("pageerror", e => errs.push(String(e))); await p.goto("file://" + tmp);
  const res = await p.evaluate(() => { const o = {}; for (const [v, x] of Object.entries(window.__api.vint)) o[v] = {SP500TR: window.__api.stats(x, "SP500TR"), RUT: window.__api.stats(x, "RUT")}; return o; });
  let n = 0, bad = 0, worst = 0;
  const near = (a, c, w, tol) => { n++; if (a === null || c === null) { if (a !== c) { bad++; console.log("MISMATCH", w, a, c); } return; }
    const g = Math.abs(a - c) / Math.max(1, Math.abs(c)); worst = Math.max(worst, g); if (g > tol) { bad++; console.log("MISMATCH", w, a, c); } };
  for (const [v, x] of Object.entries(M.vintages)) for (const k of ["SP500TR", "RUT"]) {
    const J = res[v][k]; near(J.tvpi, x.tvpi, v + " tvpi", 1e-12); near(J.dpi, x.dpi, v + " dpi", 1e-12);
    near(J.pme, x["ks_pme_" + k], `${v} pme ${k}`, 1e-9); near(J.alpha, x["direct_alpha_" + k], `${v} alpha ${k}`, 1e-9); near(J.irr, x.irr_reconstructed, v + " irr", 1e-9); }
  await p.selectOption("#b", "RUT"); n++; if (!/PME/.test(await p.textContent("#kp"))) bad++;
  await p.selectOption("#b", "SP500TR"); await p.selectOption("#v", "2015"); await p.waitForTimeout(300);
  await p.screenshot({path: path.join(root, "outputs/dashboard_screenshot.png"), fullPage: false});
  if (errs.length) { bad += errs.length; console.log(errs); }
  console.log(`dashboard: checked ${n} values, mismatches ${bad}, worst gap ${worst.toExponential(1)}`); await b.close(); process.exit(bad ? 1 : 0);
})();
