import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, expect, test, vi } from "vitest";
import { api } from "./api";
import { Notifications } from "./Notifications";

vi.mock("./api", async (original) => ({
  ...(await original<typeof import("./api")>()),
  api: vi.fn(),
}));
beforeEach(() => {
  vi.mocked(api).mockReset();
});
const item = {
  id: 5,
  title: "Заявка одобрена",
  body: "Комментарий: <script>спасибо</script>",
  project_id: 7,
  created_at: "2026-12-01T12:00:00Z",
  read_at: null,
};
function listing(items = [item], unread = 1, total = items.length) {
  return { items, total, page: 1, page_size: 5, unread_count: unread };
}
function mount() {
  return render(
    <MemoryRouter>
      <Notifications />
    </MemoryRouter>,
  );
}

test("preserves focused notification while polling and after a poll fails", async () => {
  vi.useFakeTimers();
  let rejectRefresh!: (error: Error) => void;
  vi.mocked(api)
    .mockResolvedValueOnce(listing())
    .mockImplementationOnce(
      () =>
        new Promise((_resolve, reject) => {
          rejectRefresh = reject;
        }),
    );
  const view = mount();
  try {
    await act(async () => {});
    const button = screen.getByRole("button", { name: "Отметить прочитанным" });
    button.focus();
    await act(async () => {
      vi.advanceTimersByTime(30000);
    });
    expect(screen.getByRole("button", { name: "Отметить прочитанным" })).toBe(
      button,
    );
    expect(button).toHaveFocus();
    await act(async () => {
      rejectRefresh(new Error("Нет соединения"));
    });
    expect(screen.getByText("Заявка одобрена")).toBeVisible();
    expect(button).toHaveFocus();
  } finally {
    view.unmount();
    vi.useRealTimers();
  }
});

test("loads inbox and marks only the selected notification as read", async () => {
  let read = false;
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") {
      read = true;
      return {};
    }
    return listing(read ? [] : [item], read ? 0 : 1);
  });
  mount();
  expect(await screen.findByText("Заявка одобрена")).toBeVisible();
  expect(screen.getByText("Непрочитанных: 1")).toBeVisible();
  expect(screen.getByText(item.body)).toBeVisible();
  expect(document.querySelector("script")).toBeNull();
  expect(screen.getByRole("link", { name: "К проекту" })).toHaveAttribute(
    "href",
    "/projects/7",
  );
  expect(api).toHaveBeenCalledTimes(1);
  await userEvent.click(
    screen.getByRole("button", { name: "Отметить прочитанным" }),
  );
  expect(api).toHaveBeenCalledWith("/notifications/5/read", { method: "POST" });
  expect(await screen.findByText("Непрочитанных: 0")).toBeVisible();
});

test("keeps notification after a failed read request", async () => {
  vi.mocked(api).mockImplementation(async (_path, options) => {
    if (options?.method === "POST") throw new Error("Нет соединения");
    return listing();
  });
  mount();
  await userEvent.click(
    await screen.findByRole("button", { name: "Отметить прочитанным" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent("Нет соединения");
  expect(screen.getByText("Заявка одобрена")).toBeVisible();
});

test("filters unread messages and refreshes the inbox", async () => {
  vi.mocked(api).mockResolvedValue(listing([], 0));
  mount();
  await screen.findByText("Уведомлений пока нет");
  await userEvent.click(screen.getByLabelText("Только непрочитанные"));
  expect(api).toHaveBeenLastCalledWith(
    "/my/notifications?page=1&unread_only=true",
  );
  await userEvent.click(
    screen.getByRole("button", { name: "Обновить уведомления" }),
  );
  expect(api).toHaveBeenCalledTimes(3);
});
