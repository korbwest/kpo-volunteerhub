import { render, screen } from "@testing-library/react";
import { expect, test, vi, beforeEach } from "vitest";
import { api } from "./api";
import { VolunteerStatistics } from "./VolunteerStatistics";
import { MemoryRouter } from "react-router-dom";
import userEvent from "@testing-library/user-event";
import Profile from "./pages/Profile";
import { ApplicationHistory } from "./ApplicationHistory";

vi.mock("./session", () => ({
  useSession: () => ({
    user: {
      id: 1,
      role: "VOLUNTEER",
      name: "Анна",
      email: "v@example.com",
      avatar_url: "",
      city: "",
      description: "",
      skills: "",
      interests: "",
    },
    loading: false,
    update: vi.fn(),
  }),
}));

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: vi.fn(),
}));
beforeEach(() => {
  vi.mocked(api).mockReset();
});

test("loads points, grade, average and relative place immediately", async () => {
  vi.mocked(api).mockResolvedValue({
    points: 45,
    completed_count: 4,
    average_rating: 8.5,
    rank: 2,
    rated_volunteers: 12,
    grade: 3,
    grade_name: "Подросший",
  });
  render(<VolunteerStatistics />);
  expect(await screen.findByText("Подросший")).toBeVisible();
  expect(screen.getByText("45")).toBeVisible();
  expect(screen.getByText("8,5 / 10")).toBeVisible();
  expect(screen.getByText("2 из 12")).toBeVisible();
  expect(api).toHaveBeenCalledWith("/my/statistics");
});

test("shows negative balance and no rating without evaluations", async () => {
  vi.mocked(api).mockResolvedValue({
    points: -5,
    completed_count: 0,
    average_rating: null,
    rank: null,
    rated_volunteers: 5,
    grade: 1,
    grade_name: "Семечко",
  });
  render(<VolunteerStatistics />);
  expect(await screen.findByText("-5")).toBeVisible();
  expect(screen.getByText("Пока нет оценок")).toBeVisible();
  expect(screen.getByText("Не присвоено")).toBeVisible();
});

test("reports loading error without inventing statistics", async () => {
  vi.mocked(api).mockRejectedValue(new Error("Нет соединения"));
  render(<VolunteerStatistics />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Нет соединения");
  expect(screen.queryByText("Семечко")).not.toBeInTheDocument();
});

test("profile refreshes achievements after cancelling completed participation", async () => {
  let cancelled = false;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (path.startsWith("/my/notifications"))
      return { items: [], total: 0, unread_count: 0, page: 1, page_size: 5 };
    if (options?.method === "POST") {
      cancelled = true;
      return {};
    }
    if (path === "/my/statistics")
      return {
        points: cancelled ? 0 : 15,
        completed_count: cancelled ? 0 : 1,
        average_rating: cancelled ? null : 8,
        rank: cancelled ? null : 1,
        rated_volunteers: cancelled ? 0 : 1,
        grade: cancelled ? 1 : 2,
        grade_name: cancelled ? "Семечко" : "Проросток",
      };
    return {
      items: [
        {
          id: 4,
          project_id: 7,
          status: cancelled ? "CANCELLED" : "COMPLETED",
          created_at: "2026-01-01T00:00:00Z",
          project: {
            id: 7,
            title: "Приют",
            status: "PUBLISHED",
            starts_at: "2026-01-01T00:00:00Z",
          },
          history: [],
        },
      ],
      total: 1,
      page: 1,
      page_size: 12,
      active_count: 0,
      limit: 10,
    };
  });
  render(
    <MemoryRouter>
      <Profile />
    </MemoryRouter>,
  );
  expect(await screen.findByText("Проросток")).toBeVisible();
  expect(
    screen.getByText("Редактировать профиль").closest("details"),
  ).not.toHaveAttribute("open");
  expect(
    screen.getByRole("heading", { name: "Заявки и история участий" }),
  ).toBeVisible();
  await userEvent.click(
    await screen.findByRole("button", { name: "Отменить заявку" }),
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Подтвердить отмену" }),
  );
  expect(await screen.findByText("Семечко")).toBeVisible();
  expect(screen.getByText("Пока нет оценок")).toBeVisible();
});

test("profile editor can be expanded and saved", async () => {
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === "PATCH")
      return { id: 1, name: "Анна", role: "VOLUNTEER" };
    if (path === "/my/statistics")
      return {
        points: 0,
        completed_count: 0,
        average_rating: null,
        rank: null,
        rated_volunteers: 0,
        grade: 1,
        grade_name: "Семечко",
      };
    return {
      items: [],
      total: 0,
      unread_count: 0,
      page: 1,
      page_size: 12,
      active_count: 0,
      limit: 10,
    };
  });
  render(
    <MemoryRouter>
      <Profile />
    </MemoryRouter>,
  );
  await userEvent.click(screen.getByText("Редактировать профиль"));
  expect(
    screen.getByText("Редактировать профиль").closest("details"),
  ).toHaveAttribute("open");
  await userEvent.type(screen.getByLabelText("Город"), "Ульяновск");
  await userEvent.click(
    screen.getByRole("button", { name: "Сохранить изменения" }),
  );
  expect(await screen.findByText("Профиль сохранён")).toBeVisible();
  expect(api).toHaveBeenCalledWith(
    "/profile",
    expect.objectContaining({
      method: "PATCH",
      body: expect.stringContaining("Ульяновск"),
    }),
  );
});

test("history distinguishes reward reversal from penalty and retains rating", () => {
  render(
    <ApplicationHistory
      events={[
        {
          id: 1,
          from_status: "APPROVED",
          to_status: "COMPLETED",
          points_delta: 15,
          rating: 8,
          comment: "",
          created_at: "2026-01-01T00:00:00Z",
        },
        {
          id: 2,
          from_status: "COMPLETED",
          to_status: "CANCELLED",
          points_delta: -15,
          rating: null,
          comment: "",
          created_at: "2026-01-02T00:00:00Z",
        },
      ]}
    />,
  );
  expect(screen.getByText(/начислено: \+15/)).toHaveTextContent(
    "оценка: 8 / 10",
  );
  expect(screen.getByText(/аннулирована награда: -15/)).not.toHaveTextContent(
    "штраф",
  );
});
