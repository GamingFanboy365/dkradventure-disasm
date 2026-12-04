// node render.js jobs.json  -> renders each job {out, view, items, opts} via render.html
const fs = require('fs'); const {chromium} = require('playwright');
(async () => {
  const jobs = JSON.parse(fs.readFileSync(process.argv[2]));
  const browser = await chromium.launch({args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']});
  let page = await browser.newPage();
  const open = async () => { await page.goto('http://127.0.0.1:8765/tools/render/render.html'); await page.waitForFunction('window.ready === true'); };
  await open();
  let done = 0, fail = 0;
  for (const j of jobs) {
    if (fs.existsSync(j.out)) { done++; continue; }
    try {
      const r = await page.evaluate(([items, view, opts]) => window.renderScene(items, view, opts), [j.items, j.view, j.opts || {}]);
      if (r) { fs.writeFileSync(j.out, Buffer.from(r.png.split(',')[1], 'base64')); done++; } else fail++;
    } catch (e) { fail++; console.error(j.out, String(e).slice(0, 200)); await page.close(); page = await browser.newPage(); await open(); }
    if ((done + fail) % 50 === 0) console.log(done, fail);
  }
  console.log('done', done, 'failed', fail);
  await browser.close();
})();
