import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { MyApplications, ProjectApplications } from "./Applications";
import { api } from "./api";
import type { Application, Project } from "./types";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: vi.fn(),
}));

const project: Project = {
  id: 7,
  owner_id: 1,
  title: "Помощь приюту",
  city: "Ульяновск",
  location: "Приют",
  starts_at: "2099-01-01T10:00:00+00:00",
  duration: 2,
  duration_unit: "HOURS",
  description: "Помощь",
  category: "ANIMALS",
  cover_url: "https://example.com/cover.jpg",
  status: "PUBLISHED",
};
const application: Application = {
  id: 4,
  project_id: 7,
  status: "PENDING",
  created_at: "2026-11-29T10:00:00+00:00",
  project,
  history: [],
};

beforeEach(() => {
  vi.mocked(api).mockReset();
});

function mount(element: React.ReactNode) {
  return render(<MemoryRouter>{element}</MemoryRouter>);
}

function listing(items: Application[], activeCount = items.length) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: 12,
    active_count: activeCount,
    limit: 10,
  };
}

test("submits an application and displays its status", async () => {
  let submitted = false;
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      submitted = true;
      return application;
    }
    return listing(submitted ? [application] : []);
  });
  mount(<ProjectApplications project={project} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Подать заявку" }),
  );
  expect(await screen.findByText("На рассмотрении")).toBeVisible();
  expect(api).toHaveBeenCalledWith("/projects/7/applications", {
    method: "POST",
  });
  expect(
    screen.queryByRole("button", { name: "Подать заявку" }),
  ).not.toBeInTheDocument();
});

test("blocks submission at the active limit", async () => {
  vi.mocked(api).mockResolvedValue(listing([], 10));
  mount(<ProjectApplications project={project} />);
  expect(await screen.findByText(/10 из 10/)).toBeVisible();
  expect(screen.getByRole("button", { name: "Подать заявку" })).toBeDisabled();
});

test("asks before cancellation and shows the approved penalty", async () => {
  let cancelled = false;
  const approved = { ...application, status: "APPROVED" as const };
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      cancelled = true;
      return { ...approved, status: "CANCELLED" };
    }
    return listing([
      { ...approved, status: cancelled ? "CANCELLED" : "APPROVED" },
    ]);
  });
  mount(<ProjectApplications project={project} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Отменить заявку" }),
  );
  expect(screen.getByText(/после начала проекта — 5 баллов/)).toBeVisible();
  expect(api).not.toHaveBeenCalledWith(
    "/applications/4/cancel",
    expect.anything(),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Оставить заявку" }),
  );
  expect(
    screen.queryByRole("button", { name: "Подтвердить отмену" }),
  ).not.toBeInTheDocument();
  await userEvent.click(
    screen.getByRole("button", { name: "Отменить заявку" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Подтвердить отмену" }),
  );
  expect(await screen.findByText("Отменена")).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Подать заявку" }),
  ).not.toBeInTheDocument();
});

test("displays a server error without losing the application", async () => {
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST")
      throw new Error("Не удалось отменить заявку");
    return listing([application]);
  });
  mount(<ProjectApplications project={project} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Отменить заявку" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Подтвердить отмену" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Не удалось отменить заявку",
  );
  expect(screen.getByText("На рассмотрении")).toBeVisible();
});

test("profile list loads immediately with project links and status", async () => {
  vi.mocked(api).mockResolvedValue(listing([application]));
  mount(<MyApplications />);
  expect(
    await screen.findByRole("link", { name: "Помощь приюту" }),
  ).toHaveAttribute("href", "/projects/7");
  expect(
    within(screen.getByRole("article")).getByText("На рассмотрении"),
  ).toBeVisible();
  expect(screen.getByText(/1 из 10/)).toBeVisible();
});

test("empty profile offers a project search", async () => {
  vi.mocked(api).mockResolvedValue(listing([]));
  mount(<MyApplications />);
  expect(await screen.findByText("У вас пока нет заявок")).toBeVisible();
  expect(screen.getByRole("link", { name: "Найти проект" })).toHaveAttribute(
    "href",
    "/",
  );
});

test("completed application can be cancelled without an additional penalty", async () => {
  vi.mocked(api).mockResolvedValue(
    listing([{ ...application, status: "COMPLETED" }]),
  );
  mount(<ProjectApplications project={{ ...project, status: "ARCHIVED" }} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Отменить заявку" }),
  );
  expect(screen.getByText(/без дополнительного штрафа/)).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Подать заявку" }),
  ).not.toBeInTheDocument();
});

test("a started project cannot receive new applications", async () => {
  vi.mocked(api).mockResolvedValue(listing([]));
  mount(
    <ProjectApplications
      project={{ ...project, starts_at: "2000-01-01T00:00:00Z" }}
    />,
  );
  expect(
    await screen.findByText("Проект уже начался. Приём заявок закрыт."),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Подать заявку" }),
  ).not.toBeInTheDocument();
});

test("submission errors offer an updated view of the limit", async () => {
  let conflicted = false;
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      conflicted = true;
      throw new Error("Достигнут лимит заявок");
    }
    return listing([], conflicted ? 10 : 9);
  });
  mount(<ProjectApplications project={project} />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Подать заявку" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Достигнут лимит заявок",
  );
  await waitFor(() =>
    expect(
      screen.getByRole("button", { name: "Подать заявку" }),
    ).toBeDisabled(),
  );
});

test("returns to the first filtered page after cancelling its last item", async () => {
  let cancelled = false;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === "POST") {
      cancelled = true;
      return { ...application, status: "CANCELLED" };
    }
    const page = Number(new URLSearchParams(path.split("?")[1]).get("page"));
    const item: Application = {
      ...application,
      status: "COMPLETED",
      project: {
        ...project,
        title: page === 2 ? "Последняя заявка" : "Первая заявка",
      },
    };
    return {
      items: page === 2 && cancelled ? [] : [item],
      total: cancelled ? 12 : 13,
      page,
      page_size: 12,
      active_count: 0,
      limit: 10,
    };
  });
  mount(<MyApplications />);
  await userEvent.selectOptions(screen.getByRole("combobox"), "COMPLETED");
  await userEvent.click(await screen.findByRole("button", { name: "Далее" }));
  expect(
    await screen.findByRole("link", { name: "Последняя заявка" }),
  ).toBeVisible();
  await userEvent.click(
    screen.getByRole("button", { name: "Отменить заявку" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Подтвердить отмену" }),
  );
  expect(
    await screen.findByRole("link", { name: "Первая заявка" }),
  ).toBeVisible();
  expect(
    screen.queryByText("Заявок с таким статусом нет"),
  ).not.toBeInTheDocument();
});
