import { expect, type Browser, type Page } from "@playwright/test";
import { randomUUID } from "node:crypto";

export const password = "Test-password-2026";
export const testHeaders = {
  Origin: "http://127.0.0.1:5180",
  "X-Test-Token": "local-browser-test-fixtures",
};

export async function register(page: Page, role = "VOLUNTEER") {
  const suffix = randomUUID().slice(0, 8);
  const account = {
    email: `${suffix}@example.com`,
    name: `Участник ${suffix}`,
    organization: `Фонд ${suffix}`,
  };
  await page.goto("/register");
  await page.getByLabel("Ваша роль").selectOption(role);
  await page.getByLabel("Имя", { exact: true }).fill(account.name);
  if (role === "ORGANIZER")
    await page.getByLabel("Название организации").fill(account.organization);
  await page.getByLabel("Email", { exact: true }).fill(account.email);
  await page.getByLabel("Пароль", { exact: true }).fill(password);
  await page
    .getByRole("button", { name: "Зарегистрироваться", exact: true })
    .click();
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByText(`Здравствуйте, ${account.name}!`)).toBeVisible();
  return account;
}

export async function organizer(browser: Browser) {
  const context = await browser.newContext({
    baseURL: "http://127.0.0.1:5180",
  });
  const page = await context.newPage();
  const account = await register(page, "ORGANIZER");
  return { context, page, account };
}

export async function createProject(page: Page, publish = true) {
  const title = `Помощь приюту ${randomUUID().slice(0, 8)}`;
  await page.goto("/manage/new");
  await page.getByLabel("Название", { exact: true }).fill(title);
  await page.getByLabel("Город", { exact: true }).fill("Ульяновск");
  await page.getByLabel("Локация").fill("Парк Победы");
  await page
    .getByLabel("Дата и время начала")
    .fill(new Date(Date.now() + 86400000 * 2).toISOString().slice(0, 16));
  await page.getByLabel("Продолжительность").fill("2");
  await page.getByLabel("Направление").selectOption("ANIMALS");
  await page
    .getByLabel("Описание")
    .fill("Уборка территории приюта и помощь животным.");
  await page
    .getByLabel("Ссылка на обложку")
    .fill("http://127.0.0.1:5180/favicon.ico");
  await page.getByRole("button", { name: "Сохранить черновик" }).click();
  await expect(page).toHaveURL(/\/manage\/\d+$/);
  const id = Number(page.url().split("/").pop());
  if (publish) {
    await page
      .getByRole("button", { name: "Опубликовать", exact: true })
      .click();
    await expect(
      page.getByRole("button", { name: "Вернуть в черновики" }),
    ).toBeVisible();
  }
  return { id, title };
}

export async function apply(page: Page, id: number) {
  await page.goto(`/projects/${id}`);
  await page
    .getByRole("button", { name: "Подать заявку", exact: true })
    .click();
  await expect(
    page
      .getByRole("region", { name: "Заявка на участие" })
      .getByText("На рассмотрении", { exact: true }),
  ).toBeVisible();
}

export async function decide(page: Page, id: number, decision = "Одобрить") {
  await page.goto(`/manage/${id}/applications`);
  await page
    .getByLabel("Комментарий к решению")
    .fill("Решение по заявке после проверки профиля.");
  await page.getByRole("button", { name: decision, exact: true }).click();
  await expect(
    page.getByText("Решение сохранено", { exact: true }),
  ).toBeVisible();
}

export async function cancel(page: Page) {
  await page
    .getByRole("button", { name: "Отменить заявку", exact: true })
    .click();
  await page
    .getByRole("button", { name: "Подтвердить отмену", exact: true })
    .click();
  await expect(
    page.locator("strong").filter({ hasText: /^Отменена$/ }),
  ).toBeVisible();
}

export function metric(page: Page, label: string) {
  return page
    .getByRole("region", { name: "Мои достижения" })
    .locator("dl > div")
    .filter({ has: page.getByText(label, { exact: true }) })
    .locator("dd");
}
