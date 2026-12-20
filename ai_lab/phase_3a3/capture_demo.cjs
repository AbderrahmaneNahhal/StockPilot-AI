// Actual browser screenshots of the isolated fixture interface. No credentials in output.
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require('../../frontend/node_modules/playwright');

const root = path.resolve(__dirname, '../..');
const output = path.join(root, 'docs', 'phase_3a3_results');
const password = fs.readFileSync(path.join(root, '.cache', 'phase3a3', 'credentials', 'fixture_user'), 'utf8').trim();
const installedEdge = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';

async function main() {
  fs.mkdirSync(output, { recursive: true });
  const browser = await chromium.launch({ headless: true, ...(fs.existsSync(installedEdge) ? { executablePath: installedEdge } : {}) });
  try {
    const page = await browser.newPage({ viewport: { width: 1480, height: 1200 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto('http://127.0.0.1:8033/#assistant');
    await page.getByPlaceholder('Votre identifiant').fill('phase3a1.fixtureoperator');
    await page.getByPlaceholder('Votre mot de passe').fill(password);
    await page.getByRole('button', { name: 'Se connecter', exact: true }).click();
    await page.getByRole('heading', { name: 'Assistant fournitures' }).waitFor({ timeout: 15000 });
    async function ask(question) {
      const prior = await page.locator('.recipe-answer').count();
      await page.getByRole('textbox', { name: 'Votre question' }).fill(question);
      await page.getByRole('button', { name: 'Envoyer' }).click();
      await page.waitForFunction(count => document.querySelectorAll('.recipe-answer').length > count, prior, { timeout: 65000 });
      await page.waitForTimeout(500);
      return page.locator('.recipe-answer').last();
    }
    const outage = process.argv.includes('--outage');
    if (outage) {
      const answer = await ask('Stock ECOLE-STY-1 au Nord et conditionnement en carton');
      if (!(await answer.innerText()).includes('Extractif')) throw Error('Le mode extractif de secours est absent.');
      await page.locator('.recipe-thread').evaluate(el => { el.scrollTop = 0; });
      await page.screenshot({ path: path.join(output, 'demonstration-repli.png') });
    } else {
      const answer = await ask('Wach n9der nrje3 ECOLE-CAH-1 et combien de pièces dispo au Nord ?');
      if (!(await answer.innerText()).includes('25')) throw Error('La preuve métier de la fixture manque.');
      await answer.locator('.recipe-citation summary').first().click();
      await page.locator('.recipe-thread').evaluate(el => { el.scrollTop = 0; });
      await page.screenshot({ path: path.join(output, 'demonstration-mixte.png') });
      console.log('Mode du scénario mixte :', await answer.locator('.recipe-answer-meta strong').innerText());
      await page.getByRole('button', { name: 'Nouvelle conversation' }).click();
      const clarify = await ask('Combien de stylos ECOLE-STY-1 sont disponibles ?');
      if (!(await clarify.innerText()).includes('Clarification')) throw Error('La clarification attendue manque.');
      await page.locator('.recipe-thread').evaluate(el => { el.scrollTop = 0; });
      await page.screenshot({ path: path.join(output, 'demonstration-clarification.png') });
    }
    if (errors.length) throw Error(errors.join('; '));
    console.log('Captures de la recette réalisées.');
  } finally { await browser.close(); }
}
main().catch(error => { console.error(error.message); process.exit(1); });
