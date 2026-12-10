/* Adhérents › Juges (plans/judges.md), through the app's routes: the page talks to a fake API. */
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter, RouterView } from "vue-router";
import { dialogs } from "../../composables/dialogs";
import type { ApiFetch } from "../../lib/api";
import type { Role } from "../../lib/roles";
import { routes } from "../../router";
import { fakeAuth, json, provided } from "../../test/harness";
import type { Judge } from "./judges";

const person = (id: number, last_name: string, first_name: string, qualifications: Judge["qualifications"] = []): Judge => ({
  id,
  user_id: id + 100,
  last_name,
  first_name,
  qualifications,
  email: `${first_name.toLowerCase()}@test.com`,
  phone: "06 12 34 56 78",
  licence: "123456",
  address: "4 Privet Drive, 69330 JONAGE",
  season: "2026-2027",
});
const JUDGES = [
  person(1, "POTTER", "Harry", [{ discipline: "bloc", level: "N1" }]),
  person(2, "GRANGER", "Hermione", [
    { discipline: "bloc", level: "local" },
    { discipline: "difficulte", level: "N1" },
  ]),
  person(3, "WEASLEY", "Ron"),
];
const SUGGESTIONS = [{ user_id: 104, last_name: "LOVEGOOD", first_name: "Luna" }];

async function render(role: Role) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const api: ApiFetch = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const path = new URL(url, "http://alj.test").pathname;
    calls.push({ method, path, body: init?.body ? JSON.parse(init.body as string) : undefined });
    if (method !== "GET") {
      return json({ status: "success" });
    }
    if (path === "/api/judges") {
      return json({ judges: JUDGES, suggestions: SUGGESTIONS });
    }
    if (path === "/api/members") {
      const members = [...JUDGES, { user_id: 105, last_name: "DIGGORY", first_name: "Cedric" }];
      return json({ season: "2026-2027", creneaux: [], members });
    }
    return json({}, 404);
  });
  const router = createRouter({ history: createMemoryHistory(), routes });
  await router.push("/bureau/adherents/juges");
  mount(RouterView, {
    attachTo: document.body,
    global: {
      plugins: [router],
      provide: provided(fakeAuth({ status: "signedIn", user: { uid: "u1", email: "u@alj.example" }, role }), api),
      stubs: { VersionBadge: true, PageLink: { template: "<a><slot /></a>" } },
    },
  });
  await flushPromises();
  const byId = (id: string) => document.querySelector<HTMLElement>(`[data-testid="${id}"]`);
  const all = (id: string) => [...document.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`)];
  const names = () => all("judge-name").map((n) => n.textContent.trim());
  const click = async (element: HTMLElement | undefined | null) => {
    element!.click();
    await flushPromises();
  };
  const choose = async (id: string, value: string) => {
    const select = byId(id) as HTMLSelectElement;
    select.value = value;
    select.dispatchEvent(new Event("change"));
    await flushPromises();
  };
  const writes = () => calls.filter((c) => c.method !== "GET");
  return { byId, all, names, click, choose, writes };
}

afterEach(() => {
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

describe("AdherentsJudgesPage", () => {
  it("lists the judges and their FFME diplomas, read only for a coach", async () => {
    const { byId, all, names, click } = await render("coach");
    expect(names()).toEqual(["GRANGER Hermione", "POTTER Harry", "WEASLEY Ron"]);
    const rows = all("data-row").map((r) => r.textContent);
    expect(rows[0]).toContain("Juge de bloc local");
    expect(rows[0]).toContain("Juge de difficulté 1");
    expect(rows[2]).toContain("Aucun diplôme dans le fichier FFME");
    expect(byId("judge-name")!.getAttribute("href")).toBe("/bureau/adherents?id=102&saison=2026-2027");
    await click(all("data-row")[0]);
    expect(byId("judge-panel")!.textContent).toContain("4 Privet Drive, 69330 JONAGE");
    expect([byId("judge-add"), byId("judge-suggestions"), byId("judge-remove")]).toEqual([null, null, null]);
  });

  it("filters on a discipline and a level held together", async () => {
    const { names, choose } = await render("coach");
    await choose("judge-level", "N1");
    expect(names()).toEqual(["GRANGER Hermione", "POTTER Harry"]);
    await choose("judge-discipline", "bloc");
    expect(names()).toEqual(["POTTER Harry"]); // Hermione's level 1 is in difficulté
  });

  it("adds a suggested member in one click", async () => {
    const { byId, click, writes } = await render("admin");
    await click(byId("judge-suggestion"));
    expect(writes()).toEqual([{ method: "POST", path: "/api/judges", body: { type: "MEMBER", user_id: 104 } }]);
  });

  it("offers the members who are not judges yet", async () => {
    const { byId, all, click, writes } = await render("admin");
    await click(byId("judge-add"));
    expect(all("judge-member").map((m) => m.textContent.trim())).toEqual(["DIGGORY Cedric"]);
    await click(all("judge-member")[0]);
    expect(writes()[0]!.body).toEqual({ type: "MEMBER", user_id: 105 });
    expect(byId("judge-add-dialog")).toBeNull();
  });

  it("removes a judge once confirmed", async () => {
    const { byId, all, click, writes } = await render("admin");
    vi.spyOn(dialogs, "confirm").mockResolvedValue(true);
    await click(all("data-row")[1]);
    await click(byId("judge-remove"));
    expect(writes()).toEqual([{ method: "DELETE", path: "/api/judges/1", body: undefined }]);
    expect(byId("judge-panel")).toBeNull();
  });
});
