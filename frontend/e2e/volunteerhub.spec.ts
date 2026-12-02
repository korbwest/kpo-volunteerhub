import { test, expect } from "@playwright/test";
import {
  apply,
  cancel,
  createProject,
  decide,
  metric,
  organizer,
  password,
  register,
  testHeaders,
} from "./helpers";

test("регистрация, редактирование профиля, выход и повторный вход", async ({
  page,
}) => {
  const account = await register(page);
  await expect(metric(page, "Баллы")).toHaveText("0");
  await expect(metric(page, "Средняя оценка")).toHaveText("Пока нет оценок");
  await page.getByText("Редактировать профиль", { exact: true }).click();
  await page.getByLabel("Город", { exact: true }).fill("Самара");
  await page.getByRole("button", { name: "Сохранить изменения" }).click();
  await expect(
    page.getByText("Профиль сохранён", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Выйти", exact: true }).click();
  await page.goto("/manage/applications");
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel("Email", { exact: true }).fill(account.email);
  await page.getByLabel("Пароль", { exact: true }).fill("wrong-password");
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.getByLabel("Пароль", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Войти", exact: true }).click();
  await expect(page).toHaveURL(/\/profile$/);
  await page.getByText("Редактировать профиль", { exact: true }).click();
  await expect(page.getByLabel("Город", { exact: true })).toHaveValue("Самара");
  await page.goto("/manage/new");
  await expect(page).toHaveURL("http://127.0.0.1:5180/");
});

test("черновик, публикация, поиск и фильтры каталогов, карточки", async ({
  page,
  browser,
}) => {
  const owner = await organizer(browser);
  try {
    const project = await createProject(owner.page, false);
    await page.goto(`/projects/${project.id}`);
    await expect(
      page.getByRole("heading", { name: project.title, exact: true }),
    ).toHaveCount(0);
    await owner.page
      .getByRole("button", { name: "Опубликовать", exact: true })
      .click();
    await expect(
      owner.page.getByRole("button", { name: "Вернуть в черновики" }),
    ).toBeVisible();
    await page.goto("/");
    await page.getByLabel("Поиск", { exact: true }).fill(project.title);
    await page.getByLabel("Город", { exact: true }).fill("Казань");
    await page.getByRole("button", { name: "Найти", exact: true }).click();
    await expect(page.getByText("Найдено: 0", { exact: true })).toBeVisible();
    await page.getByLabel("Город", { exact: true }).fill("Ульяновск");
    await page.getByLabel("Направление").selectOption("ANIMALS");
    await page.getByRole("button", { name: "Найти", exact: true }).click();
    await expect(page.getByText("Найдено: 1", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: project.title, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: project.title, exact: true }),
    ).toBeVisible();
    await owner.page.goto("/profile");
    await owner.page
      .getByText("Редактировать профиль", { exact: true })
      .click();
    await owner.page.getByLabel("Город", { exact: true }).fill("Ульяновск");
    await owner.page
      .getByRole("button", { name: "Сохранить изменения" })
      .click();
    await expect(
      owner.page.getByText("Профиль сохранён", { exact: true }),
    ).toBeVisible();
    await page.goto("/organizations");
    await page
      .getByLabel("Поиск", { exact: true })
      .fill(owner.account.organization);
    await page.getByLabel("Город", { exact: true }).fill("Ульяновск");
    await page.getByRole("button", { name: "Найти", exact: true }).click();
    await expect(page.getByText("Найдено: 1", { exact: true })).toBeVisible();
    await page
      .getByRole("link", { name: owner.account.organization, exact: true })
      .click();
    await expect(
      page.getByRole("heading", {
        name: owner.account.organization,
        exact: true,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("link", { name: project.title, exact: true }),
    ).toBeVisible();
  } finally {
    await owner.context.close();
  }
});

test("одобрение, профиль участника, уведомление, завершение и аннулирование результата", async ({
  page,
  browser,
}) => {
  const owner = await organizer(browser);
  try {
    const project = await createProject(owner.page);
    const volunteer = await register(page);
    await apply(page, project.id);
    await owner.page.goto(`/manage/${project.id}/applications`);
    await owner.page
      .getByRole("link", { name: volunteer.name, exact: true })
      .click();
    await expect(
      owner.page.getByRole("heading", { name: volunteer.name, exact: true }),
    ).toBeVisible();
    await expect(
      owner.page.getByText(volunteer.email, { exact: true }),
    ).toHaveCount(0);
    await decide(owner.page, project.id);
    await page.goto("/profile");
    const notifications = page.getByRole("region", { name: "Уведомления" });
    await expect(
      notifications.getByText("Непрочитанных: 1", { exact: true }),
    ).toBeVisible();
    await expect(notifications).toContainText("Решение по заявке");
    await notifications
      .getByRole("button", { name: "Отметить прочитанным" })
      .click();
    await expect(
      notifications.getByText("Непрочитанных: 0", { exact: true }),
    ).toBeVisible();
    const started = await page.request.post(
      `/api/__test__/projects/${project.id}/start`,
      { headers: testHeaders },
    );
    expect(started.ok()).toBeTruthy();
    await owner.page.reload();
    await owner.page.getByLabel("Оценка волонтёру").selectOption("9");
    await owner.page
      .getByRole("button", { name: "Подтвердить выполнение" })
      .click();
    await expect(
      owner.page.getByText("Решение сохранено", { exact: true }),
    ).toBeVisible();
    await page.reload();
    await expect(metric(page, "Баллы")).toHaveText("15");
    await expect(metric(page, "Завершено проектов")).toHaveText("1");
    await expect(metric(page, "Средняя оценка")).toHaveText("9 / 10");
    await expect(
      page.getByRole("region", { name: "Мои достижения" }),
    ).toContainText("Проросток");
    await owner.page.goto("/profile");
    const dashboard = owner.page.getByRole("region", {
      name: "Статистика организатора",
    });
    await expect(
      dashboard
        .locator("dl > div")
        .filter({ hasText: "Уникальных участников" })
        .locator("dd"),
    ).toHaveText("1");
    await expect(
      dashboard
        .locator("dl > div")
        .filter({ hasText: "Завершённых участий" })
        .locator("dd"),
    ).toHaveText("1");
    await dashboard
      .getByText("Последние созданные проекты", { exact: false })
      .click();
    await expect(
      dashboard.getByRole("link", { name: project.title, exact: true }),
    ).toBeVisible();
    await cancel(page);
    await expect(metric(page, "Баллы")).toHaveText("0");
    await expect(metric(page, "Завершено проектов")).toHaveText("0");
    await expect(metric(page, "Средняя оценка")).toHaveText("Пока нет оценок");
  } finally {
    await owner.context.close();
  }
});

test("лимит десяти активных заявок и освобождение места после отмены", async ({
  page,
  browser,
}) => {
  test.setTimeout(90_000);
  const owner = await organizer(browser);
  try {
    // Prepare eleven projects through the real API; submissions and cancellation use the UI.
    const session = await (await owner.page.request.get("/api/auth/me")).json();
    const headers = {
      Origin: testHeaders.Origin,
      "X-CSRF-Token": session.csrf_token,
    };
    const ids: number[] = [];
    for (let index = 0; index < 11; index++) {
      const response = await owner.page.request.post("/api/projects", {
        headers,
        data: {
          title: `Проект для лимита ${index}`,
          city: "Самара",
          location: "Парк",
          starts_at: new Date(Date.now() + 86400000 * 2).toISOString(),
          duration: 2,
          duration_unit: "HOURS",
          description: "Подготовка тестовых данных для проверки лимита.",
          category: "ECOLOGY",
          cover_url: "http://127.0.0.1:5180/favicon.ico",
        },
      });
      expect(response.status()).toBe(201);
      const project = await response.json();
      expect(
        (
          await owner.page.request.post(`/api/projects/${project.id}/status`, {
            headers,
            data: { status: "PUBLISHED" },
          })
        ).ok(),
      ).toBeTruthy();
      ids.push(project.id);
    }
    await register(page);
    for (const id of ids.slice(0, 10)) await apply(page, id);
    await page.goto(`/projects/${ids[10]}`);
    await expect(
      page.getByText("Активные заявки: 10 из 10", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Подать заявку", exact: true }),
    ).toBeDisabled();
    await page.goto(`/projects/${ids[0]}`);
    await cancel(page);
    await apply(page, ids[10]);
    await page.goto(`/projects/${ids[0]}`);
    await expect(
      page.getByRole("button", { name: "Подать заявку", exact: true }),
    ).toHaveCount(0);
    await page.goto("/profile");
    await expect(metric(page, "Баллы")).toHaveText("0");
  } finally {
    await owner.context.close();
  }
});

for (const started of [false, true]) {
  test(`отмена одобренной заявки ${started ? "после" : "до"} начала и сохранение архива`, async ({
    page,
    browser,
  }) => {
    const owner = await organizer(browser);
    try {
      const project = await createProject(owner.page);
      await register(page);
      await apply(page, project.id);
      await decide(owner.page, project.id);
      if (started)
        expect(
          (
            await page.request.post(
              `/api/__test__/projects/${project.id}/start`,
              { headers: testHeaders },
            )
          ).ok(),
        ).toBeTruthy();
      await page.goto("/profile");
      await cancel(page);
      await expect(metric(page, "Баллы")).toHaveText(started ? "-5" : "-1");
      await owner.page.goto(`/manage/${project.id}`);
      owner.page.once("dialog", (dialog) => dialog.accept());
      await owner.page
        .getByRole("button", { name: "Архивировать", exact: true })
        .click();
      await expect(
        owner.page.getByText("Проект сохранён в архиве.", { exact: false }),
      ).toBeVisible();
      await page.reload();
      await expect(
        page.getByRole("region", { name: "Мои заявки" }),
      ).toContainText("В архиве");
      await page
        .getByRole("region", { name: "Мои заявки" })
        .getByRole("link", { name: project.title })
        .click();
      await expect(
        page.getByRole("heading", { name: project.title, exact: true }),
      ).toBeVisible();
      await expect(
        page.getByRole("button", { name: "Подать заявку", exact: true }),
      ).toHaveCount(0);
      await page.getByRole("button", { name: "Выйти", exact: true }).click();
      const response = await page.request.get(`/api/projects/${project.id}`);
      expect(response.status()).toBe(404);
    } finally {
      await owner.context.close();
    }
  });
}

test("отказ с причиной запрещает повторную подачу", async ({
  page,
  browser,
}) => {
  const owner = await organizer(browser);
  try {
    const project = await createProject(owner.page);
    await register(page);
    await apply(page, project.id);
    await decide(owner.page, project.id, "Отклонить");
    await page.reload();
    const application = page.getByRole("region", { name: "Заявка на участие" });
    await expect(
      application.getByText("Отклонена", { exact: true }),
    ).toBeVisible();
    await expect(application).toContainText("Решение по заявке");
    await expect(application).toContainText(
      "Повторная подача на этот проект недоступна",
    );
    await expect(
      page.getByRole("button", { name: "Подать заявку", exact: true }),
    ).toHaveCount(0);
  } finally {
    await owner.context.close();
  }
});

test("решение доставляется через SMTP в тестовый почтовый ящик", async ({
  page,
  browser,
  request,
}) => {
  test.skip(
    process.env.E2E_SQLITE === "1",
    "SMTP проверяется в полном PostgreSQL/Mailpit стенде",
  );
  const owner = await organizer(browser);
  try {
    const project = await createProject(owner.page);
    const volunteer = await register(page);
    await apply(page, project.id);
    await decide(owner.page, project.id);
    expect(
      (
        await page.request.post("/api/__test__/deliver", {
          headers: testHeaders,
        })
      ).ok(),
    ).toBeTruthy();
    const response = await request.get(
      `${process.env.E2E_MAILPIT_URL || "http://127.0.0.1:8025"}/api/v1/messages`,
    );
    expect(response.ok()).toBeTruthy();
    const inbox = await response.json();
    const message = inbox.messages.find((item: { To: { Address: string }[] }) =>
      item.To.some((to) => to.Address === volunteer.email),
    );
    expect(message).toBeTruthy();
    const content = await request.get(
      `${process.env.E2E_MAILPIT_URL || "http://127.0.0.1:8025"}/api/v1/message/${message.ID}`,
    );
    expect(content.ok()).toBeTruthy();
    expect((await content.json()).Text).toContain(project.title);
  } finally {
    await owner.context.close();
  }
});
