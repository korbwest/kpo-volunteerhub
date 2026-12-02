import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { api, ApiError } from "../api";
import type {
  OrganizerApplication,
  VolunteerProfile as Volunteer,
} from "../types";
import OrganizerApplications from "./OrganizerApplications";
import VolunteerProfile from "./VolunteerProfile";
import { MyApplications } from "../Applications";

let role = "ORGANIZER";
vi.mock("../session", () => ({
  useSession: () => ({
    user: role === "GUEST" ? null : { id: 1, role },
    loading: false,
  }),
}));
vi.mock("../api", async (original) => ({
  ...(await original<typeof import("../api")>()),
  api: vi.fn(),
}));

const application: OrganizerApplication = {
  id: 8,
  project_id: 7,
  status: "PENDING",
  created_at: "2026-12-01T10:00:00Z",
  history: [],
  project: {
    id: 7,
    title: "Помощь приюту",
    status: "PUBLISHED",
    starts_at: "2099-01-01T00:00:00Z",
  },
  volunteer: { id: 2, name: "Анна", city: "Ульяновск", avatar_url: "" },
};
const profile: Volunteer = {
  ...application.volunteer,
  description: "Помогаю животным",
  skills: "Первая помощь",
  interests: "Экология",
};

beforeEach(() => {
  role = "ORGANIZER";
  vi.mocked(api).mockReset();
});

test("requires a rating to complete approved participation", async () => {
  let completed = false;
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      completed = true;
      return {};
    }
    return listing([
      {
        ...application,
        status: completed ? "COMPLETED" : "APPROVED",
        project: { ...application.project, starts_at: "2020-01-01T00:00:00Z" },
      },
    ]);
  });
  mount();
  const button = await screen.findByRole("button", {
    name: "Подтвердить выполнение",
  });
  expect(button).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText("Оценка волонтёру"), "9");
  await userEvent.click(button);
  expect(api).toHaveBeenCalledWith("/applications/8/complete", {
    method: "POST",
    body: JSON.stringify({ rating: 9, comment: "" }),
  });
  expect(
    await screen.findByText("Участие завершено", { selector: "strong" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Подтвердить выполнение" }),
  ).not.toBeInTheDocument();
});

test("does not offer completion before project start", async () => {
  vi.mocked(api).mockResolvedValue(
    listing([{ ...application, status: "APPROVED" }]),
  );
  mount();
  await screen.findByText("Одобрена", { selector: "strong" });
  expect(
    screen.queryByRole("button", { name: "Подтвердить выполнение" }),
  ).not.toBeInTheDocument();
});

function mount(path = "/manage/applications") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route
          path="/manage/applications"
          element={<OrganizerApplications />}
        />
        <Route
          path="/manage/:id/applications"
          element={<OrganizerApplications />}
        />
        <Route path="/volunteers/:id" element={<VolunteerProfile />} />
        <Route path="/login" element={<p>Вход в аккаунт</p>} />
        <Route path="/" element={<p>Каталог проектов</p>} />
      </Routes>
    </MemoryRouter>,
  );
}
function listing(items = [application], page = 1, total = items.length) {
  return { items, total, page, page_size: 12 };
}

test("lists applicants and opens their profile", async () => {
  vi.mocked(api).mockImplementation(async (path) =>
    path === "/volunteers/2" ? profile : listing(),
  );
  mount();
  expect(
    await screen.findByRole("link", { name: "Помощь приюту" }),
  ).toHaveAttribute("href", "/projects/7");
  await userEvent.click(screen.getByRole("link", { name: "Анна" }));
  expect(await screen.findByText("Первая помощь")).toBeVisible();
  expect(screen.getByText("Экология")).toBeVisible();
});

test.each(["APPROVED", "REJECTED"])(
  "requires a comment and sends %s once",
  async (status) => {
    let decided = false;
    vi.mocked(api).mockImplementation(async (_path, options) => {
      if (options?.method === "POST") {
        decided = true;
        return { ...application, status };
      }
      return listing(decided ? [] : [application]);
    });
    mount();
    const button = await screen.findByRole("button", {
      name: status === "APPROVED" ? "Одобрить" : "Отклонить",
    });
    expect(button).toBeDisabled();
    await userEvent.type(
      screen.getByRole("textbox", { name: "Комментарий к решению" }),
      "  Причина решения  ",
    );
    await userEvent.click(button);
    expect(api).toHaveBeenCalledWith("/applications/8/decision", {
      method: "POST",
      body: JSON.stringify({ status, comment: "Причина решения" }),
    });
    expect(await screen.findByText("Решение сохранено")).toBeVisible();
    expect(
      screen.queryByRole("button", { name: "Одобрить" }),
    ).not.toBeInTheDocument();
  },
);

test("refreshes a stale application after a conflict", async () => {
  let cancelled = false;
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      cancelled = true;
      throw new ApiError("Заявка уже отменена", 409);
    }
    return listing([
      { ...application, status: cancelled ? "CANCELLED" : "PENDING" },
    ]);
  });
  mount();
  await userEvent.type(
    await screen.findByRole("textbox", { name: "Комментарий к решению" }),
    "Причина",
  );
  await userEvent.click(screen.getByRole("button", { name: "Одобрить" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Заявка уже отменена",
  );
  expect(
    await screen.findByText("Отменена", { selector: "strong" }),
  ).toBeVisible();
  expect(
    screen.queryByRole("button", { name: "Одобрить" }),
  ).not.toBeInTheDocument();
});

test("retains the comment after a network error", async () => {
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") throw new Error("Нет соединения");
    return listing();
  });
  mount();
  await userEvent.type(
    await screen.findByRole("textbox", { name: "Комментарий к решению" }),
    "Причина",
  );
  await userEvent.click(screen.getByRole("button", { name: "Отклонить" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Нет соединения");
  expect(
    screen.getByRole("textbox", { name: "Комментарий к решению" }),
  ).toHaveValue("Причина");
  expect(screen.getByRole("button", { name: "Отклонить" })).toBeEnabled();
});

test("filters a specific project and searches applicants", async () => {
  vi.mocked(api).mockResolvedValue(listing());
  mount("/manage/7/applications");
  await screen.findByRole("link", { name: "Анна" });
  expect(api).toHaveBeenCalledWith(expect.stringContaining("project_id=7"));
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Статус заявки" }),
    "REJECTED",
  );
  await userEvent.type(screen.getByRole("textbox", { name: "Поиск" }), "Анна");
  await userEvent.click(screen.getByRole("button", { name: "Найти" }));
  expect(api).toHaveBeenLastCalledWith(
    expect.stringContaining("status=REJECTED"),
  );
  const lastPath = vi.mocked(api).mock.calls.at(-1)?.[0] || "";
  expect(new URLSearchParams(lastPath.split("?")[1]).get("search")).toBe(
    "Анна",
  );
});

test("returns to page one after deciding the last filtered item", async () => {
  let decided = false;
  vi.mocked(api).mockImplementation(async (path, options) => {
    if (options?.method === "POST") {
      decided = true;
      return { ...application, status: "REJECTED" };
    }
    const page = Number(new URLSearchParams(path.split("?")[1]).get("page"));
    return listing(
      page === 2 && decided
        ? []
        : [
            {
              ...application,
              volunteer: {
                ...application.volunteer,
                name: page === 2 ? "Последний заявитель" : "Первый заявитель",
              },
            },
          ],
      page,
      decided ? 12 : 13,
    );
  });
  mount();
  await userEvent.selectOptions(
    screen.getByRole("combobox", { name: "Статус заявки" }),
    "PENDING",
  );
  await userEvent.click(await screen.findByRole("button", { name: "Далее" }));
  await screen.findByRole("link", { name: "Последний заявитель" });
  await userEvent.type(
    screen.getByRole("textbox", { name: "Комментарий к решению" }),
    "Причина",
  );
  await userEvent.click(screen.getByRole("button", { name: "Отклонить" }));
  expect(
    await screen.findByRole("link", { name: "Первый заявитель" }),
  ).toBeVisible();
});

test.each(["APPROVED", "REJECTED", "CANCELLED", "COMPLETED"] as const)(
  "does not offer decisions for %s",
  async (status) => {
    vi.mocked(api).mockResolvedValue(listing([{ ...application, status }]));
    mount();
    await screen.findByRole("link", { name: "Анна" });
    expect(
      screen.queryByRole("button", { name: "Одобрить" }),
    ).not.toBeInTheDocument();
  },
);

test.each(["GUEST", "VOLUNTEER"])(
  "blocks organizer screens for %s",
  async (value) => {
    role = value;
    mount();
    expect(
      await screen.findByText(
        value === "GUEST" ? "Вход в аккаунт" : "Каталог проектов",
      ),
    ).toBeVisible();
    expect(api).not.toHaveBeenCalled();
  },
);

test("shows the organizer comment in volunteer history as text", async () => {
  vi.mocked(api).mockResolvedValue({
    ...listing([
      {
        ...application,
        status: "REJECTED",
        history: [
          {
            id: 1,
            from_status: "PENDING",
            to_status: "REJECTED",
            points_delta: 0,
            rating: null,
            created_at: "2026-12-01T10:00:00Z",
            comment: "Нужен опыт <script>alert(1)</script>",
          },
        ],
      },
    ]),
    active_count: 0,
    limit: 10,
  });
  render(
    <MemoryRouter>
      <MyApplications />
    </MemoryRouter>,
  );
  const history = await screen.findByRole("list", { name: "История заявки" });
  expect(
    within(history).getByText("Нужен опыт <script>alert(1)</script>"),
  ).toBeVisible();
  expect(history.querySelector("script")).toBeNull();
});
