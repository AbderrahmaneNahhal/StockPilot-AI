// Capture the actual isolated browser conversation; credentials are never printed.
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../../frontend/node_modules/playwright');
const root = path.resolve(__dirname, '../..');
const output = path.join(root, 'docs', 'phase_3b_results');
const password = fs.readFileSync(path.join(root, '.cache', 'phase3b', 'credentials', 'fixture_user'), 'utf8').trim();
const edge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

async function main() {
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, ...(fs.existsSync(edge) ? { executablePath: edge } : {}) });
  try {
    const page = await browser.newPage({ viewport: { width: 1480, height: 1200 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('http://127.0.0.1:8034/#assistant');
    await page.getByPlaceholder('Votre identifiant').fill('phase3a1.fixtureoperator');
    await page.getByPlaceholder('Votre mot de passe').fill(password);
    await page.getByRole('button', { name: 'Se connecter', exact: true }).click();
    await page.getByRole('heading', { name: 'Assistant fournitures' }).waitFor({ timeout: 15000 });
    async function ask(question) {
      const prior = await page.locator('.recipe-answer').count();
      await page.getByRole('textbox', { name: 'Votre question' }).fill(question);
      await page.getByRole('button', { name: 'Envoyer' }).click();
      await page.waitForFunction(count => document.querySelectorAll('.recipe-answer,.recipe-error').length > count, prior, { timeout: 30000 });
      if (await page.locator('.recipe-error').count()) throw Error(await page.locator('.recipe-error').last().innerText());
      await page.waitForTimeout(500);
      return page.locator('.recipe-answer').last();
    }
    const first = await ask('Bghit 3 cartons dyal stylos BIC.');
    if (await first.locator('.recipe-choices button').count() !== 2) throw Error('Two visible variants expected');
    await page.screenshot({ path: path.join(output, '01-clarification.png') });
    const second = await ask('Les stylos bleus.');
    if (!(await second.innerText()).includes('60') || !(await second.innerText()).includes('75')) throw Error('Missing verified numbers');
    await page.screenshot({ path: path.join(output, '02-reprise.png') });
    const third = await ask('Wach n9der nrje3hom ila 7ellit emballage ?');
    if (await third.locator('.recipe-citation').count() !== 5) throw Error('Five citations expected');
    await third.locator('.recipe-citation summary').first().click();
    await page.locator('.recipe-thread').evaluate(el => { el.scrollTop = el.scrollHeight; });
    await page.screenshot({ path: path.join(output, '03-retour-citations.png') });
    if (errors.length) throw Error(errors.join(', '));
    console.log('Three real conversation screenshots captured.');
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error.message); process.exit(1); });
