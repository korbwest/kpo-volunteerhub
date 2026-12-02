import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { api } from "./api";
import { OrganizerDashboard } from "./OrganizerDashboard";
import { Manage } from "./pages/Manage";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: vi.fn(),
}));
vi.mock("./session", () => ({
  useSession: () => ({ user: { id: 1, role: "ORGANIZER" }, loading: false }),
}));
beforeEach(() => {
  vi.mocked(api).mockReset();
});
const dashboard = {
  project_count: 7,
  projects_by_status: { DRAFT: 1, PUBLISHED: 5, ARCHIVED: 1 },
  participant_count: 3,
  pending_count: 2,
  completed_count: 4,
  recent_projects: [
    {
      id: 9,
      title: "Помощь приюту",
      status: "PUBLISHED",
      participant_count: 3,
      pending_count: 2,
    },
  ],
};

test("shows statistics and links to projects and their applications", async () => {
  vi.mocked(api).mockResolvedValue(dashboard);
  render(
    <MemoryRouter>
      <OrganizerDashboard />
    </MemoryRouter>,
  );
  expect(await screen.findByText("7")).toBeVisible();
  expect(screen.getByText("Уникальных участников")).toBeVisible();
  expect(screen.getByRole("link", { name: "Опубликовано: 5" })).toHaveAttribute(
    "href",
    "/manage?status=PUBLISHED",
  );
  await userEvent.click(screen.getByText("Последние созданные проекты"));
  expect(screen.getByRole("link", { name: "Помощь приюту" })).toHaveAttribute(
    "href",
    "/manage/9",
  );
  expect(screen.getByRole("link", { name: "Заявки проекта" })).toHaveAttribute(
    "href",
    "/manage/9/applications",
  );
});

test("offers creating the first project for an empty dashboard", async () => {
  vi.mocked(api).mockResolvedValue({
    ...dashboard,
    project_count: 0,
    recent_projects: [],
    participant_count: 0,
    pending_count: 0,
    completed_count: 0,
    projects_by_status: { DRAFT: 0, PUBLISHED: 0, ARCHIVED: 0 },
  });
  render(
    <MemoryRouter>
      <OrganizerDashboard />
    </MemoryRouter>,
  );
  expect(await screen.findByText("У вас пока нет проектов")).toBeVisible();
  expect(screen.getByRole("link", { name: "Создать проект" })).toHaveAttribute(
    "href",
    "/manage/new",
  );
});

test("shows errors without fabricated statistics", async () => {
  vi.mocked(api).mockRejectedValue(
    new Error("Не удалось загрузить статистику"),
  );
  render(
    <MemoryRouter>
      <OrganizerDashboard />
    </MemoryRouter>,
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Не удалось загрузить статистику",
  );
  expect(screen.queryByText("Уникальных участников")).not.toBeInTheDocument();
});

test("opens project status from URL and updates the filter", async () => {
  vi.mocked(api).mockResolvedValue({
    items: [],
    total: 0,
    page: 1,
    page_size: 12,
  });
  render(
    <MemoryRouter initialEntries={["/manage?status=ARCHIVED"]}>
      <Manage />
    </MemoryRouter>,
  );
  expect(screen.getByLabelText("Статус")).toHaveValue("ARCHIVED");
  expect(api).toHaveBeenCalledWith("/my/projects?page=1&status=ARCHIVED");
  await userEvent.selectOptions(screen.getByLabelText("Статус"), "DRAFT");
  expect(api).toHaveBeenLastCalledWith("/my/projects?page=1&status=DRAFT");
});
