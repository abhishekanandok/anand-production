import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { LiveWebPanel } from "@/components/editor/LiveWebPanel";
import type { WebKnowledge } from "@/types/studio";

const knowledge: WebKnowledge = {
  project_id: "p1",
  mode: "auto",
  wanted: true,
  today: "2026-12-05",
  gathered_on: "2026-12-05",
  items: [
    {
      id: "K1",
      kind: "news",
      title: "Stocks slide after surprise tariff announcement",
      publisher: "Reuters",
      published: "2026-12-04",
      url: "https://www.reuters.com/markets/x",
      summary: "The index fell 3.2%.",
      how_to_use: "hook",
      verified: true,
      stale: false,
    },
    {
      id: "K2",
      kind: "news",
      title: "An old crash",
      publisher: "Reuters",
      published: "2020-03-16",
      url: "https://www.reuters.com/old",
      summary: "",
      how_to_use: "",
      verified: true,
      stale: true,
    },
  ],
};

describe("LiveWebPanel", () => {
  it("lists dated findings with links and marks older news as background", () => {
    render(<LiveWebPanel knowledge={knowledge} onRefresh={vi.fn()} />);
    const link = screen.getByRole("link", { name: /Stocks slide/ });
    expect(link).toHaveAttribute("href", "https://www.reuters.com/markets/x");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.getByText(/1 older item not presented as news/)).toBeInTheDocument();
    expect(screen.getByText(/older, used as background only/)).toBeInTheDocument();
  });

  it("searches again on demand", async () => {
    const onRefresh = vi.fn().mockResolvedValue(undefined);
    render(<LiveWebPanel knowledge={knowledge} onRefresh={onRefresh} />);
    fireEvent.click(screen.getByRole("button", { name: /Search again/ }));
    await waitFor(() => expect(onRefresh).toHaveBeenCalledTimes(1));
  });

  it("shows a search error", async () => {
    const onRefresh = vi.fn().mockRejectedValue(new Error("Rate limited"));
    render(<LiveWebPanel knowledge={{ ...knowledge, items: [], gathered_on: null }} onRefresh={onRefresh} />);
    expect(screen.getByText(/Searched when production starts/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Search now/ }));
    expect(await screen.findByText("Rate limited")).toBeInTheDocument();
  });
});
