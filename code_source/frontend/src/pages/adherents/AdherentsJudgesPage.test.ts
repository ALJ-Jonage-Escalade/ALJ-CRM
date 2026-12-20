/* Adhérents › Juges (plans/judges.md), through the app's routes: the page talks to a fake API. */
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createMemoryHistory, createRouter, RouterView } from "vue-router";
import { dialogs } from "../../composables/dialogs";
import type { ApiFetch } from "../../lib/api";
import type { Schemas } from "../../lib/client";
import type { Role } from "../../lib/roles";
import { routes } from "../../router";
import { fakeAuth, json, provided } from "../../test/harness";
import type { Judge } from "./judges";

type Held = Judge["qualifications"][number];
/** A diploma of the FFME file: no date. */
const held = (discipline: Held["discipline"], level: Held["level"]): Held => ({
  discipline,
  level,
  date: null,
  expires_on: null,
  expired: false,
});

const person = (id: number, last_name: string, first_name: string, qualifications: Judge["qualifications"] = []): Judge => ({
  id,
  type: "MEMBER",
  user_id: id + 100,
  child_name: "",
  last_name,
  first_name,
  qualifications,
  email: `${first_name.toLowerCase()}@test.com`,
  phone: "06 12 34 56 78",
  licence: "123456",
  address: "4 Privet Drive, 69330 JONAGE",
  season: "2026-2027",
  season_competition_count: 0,
  last_competition_date: null,
  competitions_by_season: [],
  children: [],
  shares_children_with: [],
  season_children_competition_count: 0,
  children_competitions_by_season: [],
});
const JUDGES = [
  person(1, "POTTER", "Harry", [held("bloc", "N1")]),
  person(2, "GRANGER", "Hermione", [held("bloc", "local"), held("difficulte", "N1")]),
  person(3, "WEASLEY", "Ron"),
];

/** Cedric's father: level 1 in bloc still valid, level 2 in difficulté expired. */
const PARENT: Judge = {
  ...person(4, "DIGGORY", "Amos", [
    { discipline: "bloc", level: "N1", date: "2026-03-14", expires_on: "2030-03-14", expired: false },
    { discipline: "difficulte", level: "N2", date: "2021-05-22", expires_on: "2025-05-22", expired: true },
  ]),
  type: "PARENT",
  user_id: 105,
  child_name: "DIGGORY Cedric",
  children: [{ user_id: 105, last_name: "DIGGORY", first_name: "Cedric", season: "2026-2027", is_reference: true }],
};

const child = (user_id: number, first_name: string, is_reference = false): Judge["children"][number] => ({
  user_id,
  last_name: "WEASLEY",
  first_name,
  season: "2026-2027",
  is_reference,
});
/** Both judges of the Weasley family, linked to the same children. */
const MOLLY: Judge = {
  ...person(5, "WEASLEY", "Molly"),
  children: [child(201, "Ginny"), child(202, "Fred")],
  shares_children_with: ["WEASLEY Arthur"],
  season_competition_count: 2,
  season_children_competition_count: 5,
};
const ARTHUR: Judge = {
  ...person(6, "WEASLEY", "Arthur"),
  children: [child(201, "Ginny")],
  shares_children_with: ["WEASLEY Molly"],
  season_competition_count: 4,
  season_children_competition_count: 3,
};

const CEDRIC_FAMILY = {
  payer: "Amos DIGGORY",
  payer_email: "amos@test.com",
  emergency_contacts: [{ name: "DIGGORY Amos", phone: "06 12 34 56 78" }],
};

type SuggestedChild = Schemas["SuggestedChild"];
const possible = (user_id: number, first_name: string, match: SuggestedChild["match"]): SuggestedChild => ({
  user_id,
  last_name: "WEASLEY",
  first_name,
  season: "2026-2027",
  match,
});
interface Suggestions {
  /** Possible children of the stored judges; null: unreadable. */
  stored?: Schemas["JudgeSuggestions"][] | null;
  /** Possible children of a parent being added, from the details typed. */
  ofParent?: (details: Schemas["ParentIdentityIn"]) => SuggestedChild[];
}

async function render(role: Role, judges: Judge[] = JUDGES, { stored = [], ofParent = () => [] }: Suggestions = {}) {
  const calls: { method: string; path: string; body?: unknown }[] = [];
  const api: ApiFetch = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    const path = new URL(url, "http://alj.test").pathname;
    const body = init?.body ? JSON.parse(init.body as string) : undefined;
    calls.push({ method, path, body });
    if (path === "/api/judges/child-suggestions") {
      if (method === "POST") {
        return json({ children: ofParent(body) });
      }
      return stored ? json({ judges: stored }) : json({ status: "error", message: "Illisible" }, 500);
    }
    if (method !== "GET") {
      return json({ status: "success" });
    }
    if (path === "/api/judges") {
      return json({ judges });
    }
    if (path === "/api/members") {
      const members = [
        ...JUDGES,
        { user_id: 105, last_name: "DIGGORY", first_name: "Cedric", raw_diplomas: "Initiateur SAE", ...CEDRIC_FAMILY },
        { user_id: 106, last_name: "LOVEGOOD", first_name: "Luna", raw_diplomas: "Initiateur SAE, Juge de difficulté 1" },
      ];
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
  const type = async (id: string, value: string) => {
    const input = byId(id) as HTMLInputElement;
    input.value = value;
    input.dispatchEvent(new Event("input"));
    await flushPromises();
  };
  // The suggestions for a parent are a POST that writes nothing
  const writes = () => calls.filter((c) => c.method !== "GET" && c.path !== "/api/judges/child-suggestions");
  return { byId, all, names, click, choose, type, writes, calls };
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
    expect(rows[0]).not.toContain("hermione@test.com"); // contact details: in the panel only
    expect(rows[0]).not.toContain("06 12 34 56 78");
    expect(all("data-row").flatMap((row) => [...row.querySelectorAll("a")])).toEqual([]); // the record opens from the panel
    await click(all("data-row")[0]);
    expect(byId("judge-record")!.textContent.trim()).toBe("GRANGER Hermione");
    expect(byId("judge-record")!.getAttribute("href")).toBe("/bureau/adherents?id=102&saison=2026-2027");
    const panel = byId("judge-panel")!.textContent;
    expect(panel).toContain("4 Privet Drive, 69330 JONAGE");
    expect(panel).toContain("hermione@test.com");
    expect(panel).toContain("06 12 34 56 78");
    expect([byId("judge-add"), byId("judge-remove")]).toEqual([null, null]);
  });

  it("shows the competitions of the season and the last one", async () => {
    const harry = { ...JUDGES[0]!, season_competition_count: 2, last_competition_date: "2026-12-12" };
    const { all } = await render("coach", [harry, JUDGES[2]!]);
    const cells = (id: string) => all(id).map((cell) => cell.textContent.trim());
    expect(cells("judge-season-competitions")).toEqual(["2", "0"]);
    expect(cells("judge-last-competition")).toEqual(["12/12/2026", "—"]);
  });

  it("lists every competition of a judge by season, with a link to each", async () => {
    const harry: Judge = {
      ...JUDGES[0]!,
      season_competition_count: 2,
      last_competition_date: "2026-12-12",
      competitions_by_season: [
        {
          season: "2026-2027",
          competitions: [
            { id: 12, name: "Coupe de l'Isère", date: "2026-12-12", discipline: "Bloc" },
            { id: 13, name: "Open de Lyon", date: "", discipline: "" },
          ],
        },
        { season: "2025-2026", competitions: [{ id: 7, name: "Coupe du Rhône", date: "2026-03-07", discipline: "Difficulté" }] },
        { season: "2024-2025", competitions: [{ id: 3, name: "Open de Jonage", date: "2025-03-08", discipline: "Escalade" }] },
      ],
    };
    const { byId, all, click } = await render("coach", [harry, JUDGES[2]!]);
    await click(all("data-row")[0]);
    const texts = (id: string) => all(id).map((element) => element.textContent.replace(/\s+/g, " ").trim());
    expect(byId("judge-competitions")!.textContent).toContain("Compétitions (4)");
    expect(texts("judge-season")).toEqual(["2026-2027 · 2", "2025-2026 · 1", "2024-2025 · 1"]);
    expect(texts("judge-competition")).toEqual([
      "12/12/2026 · Coupe de l'Isère · Bloc",
      "date inconnue · Open de Lyon",
      "07/03/2026 · Coupe du Rhône · Difficulté",
      "08/03/2025 · Open de Jonage", // « Escalade » says nothing more
    ]);
    expect(all("judge-competition")[0]!.querySelector("a")!.getAttribute("href")).toBe("/bureau/competitions?id=12");
    await click(all("data-row")[1]);
    expect(byId("judge-competitions")!.textContent).toContain("Aucune compétition");
  });

  it("filters on a discipline and a level held together", async () => {
    const { names, choose } = await render("coach");
    await choose("judge-level", "N1");
    expect(names()).toEqual(["GRANGER Hermione", "POTTER Harry"]);
    await choose("judge-discipline", "bloc");
    expect(names()).toEqual(["POTTER Harry"]); // Hermione's level 1 is in difficulté
  });

  it("offers the members who are not judges yet", async () => {
    const { byId, all, click, writes } = await render("admin");
    await click(byId("judge-add"));
    expect(all("judge-member").map((m) => m.textContent.trim())).toEqual(["DIGGORY Cedric", "LOVEGOOD Luna"]);
    await click(byId("judge-diploma-only"));
    expect(all("judge-member").map((m) => m.textContent.trim())).toEqual(["LOVEGOOD Luna"]);
    await click(byId("judge-diploma-only"));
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

  it("shows a parent with their child and the expiry of their qualifications", async () => {
    const { byId, all, click } = await render("coach", [PARENT, ...JUDGES]);
    const [amos, hermione] = all("data-row");
    expect(amos!.textContent).toContain("Parent de DIGGORY Cedric");
    expect(amos!.textContent).toContain("jusqu'au 14/03/2030");
    expect(amos!.textContent).toContain("⚠️ expiré");
    expect(amos!.querySelector("a")).toBeNull();
    expect(hermione!.textContent).toContain("Adhérent");
    expect(hermione!.textContent).not.toContain("jusqu'au");
    await click(amos);
    expect(byId("judge-panel")!.textContent).toContain("Parent de DIGGORY Cedric");
    expect(all("judge-record").map((link) => link.textContent.trim())).toEqual(["DIGGORY Cedric"]); // Amos has no record
    expect(byId("judge-no-record")!.textContent.trim()).toBe("DIGGORY Amos");
    expect(byId("judge-no-record")!.title).toBe("Juge parent, aucune fiche d'adhérent");
    expect(byId("judge-record")!.getAttribute("href")).toBe("/bureau/adherents?id=105&saison=2026-2027");
    expect(byId("judge-edit")).toBeNull();
  });

  it("filters on the validity of the qualification held", async () => {
    const { names, choose } = await render("coach", [PARENT, ...JUDGES]);
    await choose("judge-validity", "expired");
    expect(names()).toEqual(["DIGGORY Amos"]);
    await choose("judge-discipline", "bloc");
    expect(names()).toEqual([]); // Amos's bloc qualification is valid
    await choose("judge-validity", "valid");
    expect(names()).toEqual(["DIGGORY Amos", "GRANGER Hermione", "POTTER Harry"]);
  });

  it("adds a parent from the details already known, once checked", async () => {
    const { byId, all, click, choose, type, writes } = await render("admin");
    await click(byId("judge-add"));
    await click(byId("judge-kind-parent"));
    // Children: the judges too (a member can be a judge and have a parent who is one)
    expect(all("judge-member")).toHaveLength(5);
    await click(all("judge-member").find((m) => m.textContent.includes("Cedric")));
    expect(all("judge-person").map((p) => p.textContent.trim())).toEqual(["DIGGORY Amos", "Autre personne"]);
    await click(all("judge-person")[0]);
    await type("parent-email", "");
    await choose("parent-bloc-level", "N1");
    await click(byId("parent-save"));
    expect(byId("parent-email-error")).not.toBeNull();
    expect(byId("parent-bloc-date-error")).not.toBeNull();
    expect(writes()).toEqual([]);
    await type("parent-email", "amos@test.com");
    await type("parent-bloc-date", "2026-03-14");
    await click(byId("parent-save"));
    expect(writes()).toEqual([
      {
        method: "POST",
        path: "/api/judges",
        body: {
          type: "PARENT",
          user_id: 105,
          last_name: "DIGGORY",
          first_name: "Amos",
          email: "amos@test.com",
          phone: "06 12 34 56 78",
          licence: "",
          qualifications: [{ discipline: "bloc", level: "N1", date: "2026-03-14" }],
          other_child_ids: [],
        },
      },
    ]);
    expect(byId("judge-add-dialog")).toBeNull();
  });

  it("edits the diplomas of a member, until the next FFME import", async () => {
    const { byId, all, click, choose, writes } = await render("admin");
    await click(all("data-row")[0]); // Hermione
    await click(byId("judge-edit"));
    expect(byId("judge-edit-dialog")!.textContent).toContain("prochain import FFME");
    expect((byId("diploma-bloc") as HTMLSelectElement).value).toBe("local");
    await choose("diploma-bloc", "N2");
    await choose("diploma-difficulte", "");
    await click(byId("diplomas-save"));
    expect(writes()).toEqual([
      { method: "PUT", path: "/api/judges/2/diplomas", body: { qualifications: [{ discipline: "bloc", level: "N2" }] } },
    ]);
    expect(byId("judge-edit-dialog")).toBeNull();
  });

  it("edits the details of a parent", async () => {
    const { byId, all, click, choose, type, writes } = await render("admin", [PARENT, ...JUDGES]);
    await click(all("data-row")[0]);
    await click(byId("judge-edit"));
    expect((byId("parent-difficulte-date") as HTMLInputElement).value).toBe("2021-05-22");
    await type("parent-difficulte-date", "2026-05-22");
    await choose("parent-bloc-level", "");
    await click(byId("parent-save"));
    expect(writes()).toEqual([
      {
        method: "PATCH",
        path: "/api/judges/4",
        body: {
          last_name: "DIGGORY",
          first_name: "Amos",
          email: "amos@test.com",
          phone: "06 12 34 56 78",
          licence: "123456",
          qualifications: [{ discipline: "difficulte", level: "N2", date: "2026-05-22" }],
        },
      },
    ]);
    expect(byId("judge-edit-dialog")).toBeNull();
  });

  describe("statistics of the parent judges", () => {
    const text = (element: Element | undefined) => element?.textContent.replace(/\s+/g, " ").trim();
    const statistics = (all: (id: string) => HTMLElement[]) =>
      all("parent-judge-row").map((name) => [...name.closest("tr")!.querySelectorAll("td")].map((cell) => text(cell)));

    it("compares the competitions judged with those of the children, the largest shortfall first", async () => {
      const { all } = await render("coach", [...JUDGES, ARTHUR, MOLLY, PARENT]);
      expect(statistics(all)).toEqual([
        ["WEASLEY Molly (avec WEASLEY Arthur)", "Ginny, Fred", "2", "5", "−3"],
        ["DIGGORY Amos", "Cedric", "0", "0", "0"],
        ["WEASLEY Arthur (avec WEASLEY Molly)", "Ginny", "4", "3", "+1"],
      ]); // the judges without children are not in it
    });

    it("follows the name search, not the filters on the qualifications", async () => {
      const { all, choose, type } = await render("coach", [...JUDGES, ARTHUR, MOLLY, PARENT]);
      await choose("judge-level", "N3");
      expect(statistics(all)).toHaveLength(3);
      await type("judge-search", "molly");
      expect(statistics(all).map((row) => row[0])).toEqual(["WEASLEY Molly (avec WEASLEY Arthur)"]);
    });

    it("opens the panel of the judge, with the competitions of the children by season", async () => {
      const competition = { date: "2026-12-12", discipline: "Bloc" };
      const molly: Judge = {
        ...MOLLY,
        children_competitions_by_season: [
          {
            season: "2026-2027",
            competitions: [
              { ...competition, id: 12, name: "Coupe de l'Isère", children: ["Ginny", "Fred"], judged: true },
              { ...competition, id: 13, name: "Open de Lyon", date: "", discipline: "", children: ["Fred"], judged: false },
            ],
          },
          {
            season: "2025-2026",
            competitions: [{ ...competition, id: 7, name: "Coupe du Rhône", date: "2026-03-07", children: ["Ginny"], judged: false }],
          },
        ],
      };
      const { byId, all, click } = await render("coach", [molly]);
      await click(all("parent-judge-row")[0]);
      expect(all("judge-child").map((link) => [text(link), link.querySelector("a")!.getAttribute("href")])).toEqual([
        ["WEASLEY Ginny", "/bureau/adherents?id=201&saison=2026-2027"],
        ["WEASLEY Fred", "/bureau/adherents?id=202&saison=2026-2027"],
      ]);
      expect(text(byId("judge-children-competitions")!)).toContain("Compétitions des enfants (3)");
      expect(all("judge-children-season").map(text)).toEqual(["2026-2027 · 2", "2025-2026 · 1"]);
      expect(all("judge-children-competition").map(text)).toEqual([
        "12/12/2026 · Coupe de l'Isère · Bloc Ginny, Fred · jugée",
        "date inconnue · Open de Lyon Fred · non jugée",
        "07/03/2026 · Coupe du Rhône · Bloc Ginny · non jugée",
      ]);
      expect([byId("child-add"), byId("child-unlink"), byId("child-reference")]).toEqual([null, null, null]); // a coach only reads
    });
  });

  describe("children of a judge, for an admin", () => {
    it("links a member, neither the judge nor a child already linked being offered", async () => {
      const harry: Judge = { ...JUDGES[0]!, children: [{ ...child(105, "Cedric"), last_name: "DIGGORY" }] };
      const { byId, all, click, type, writes } = await render("admin", [harry]);
      await click(all("data-row")[0]);
      await click(byId("child-add"));
      expect(all("judge-member").map((m) => m.textContent.trim())).toEqual(["GRANGER Hermione", "LOVEGOOD Luna", "WEASLEY Ron"]);
      await type("judge-member-search", "luna");
      await click(all("judge-member")[0]);
      expect(writes()).toEqual([{ method: "PUT", path: "/api/judges/1/children/106", body: { status: "linked" } }]);
      expect(byId("judge-child-dialog")).toBeNull();
      expect(byId("judge-panel")).not.toBeNull();
    });

    it("unlinks a child and changes the one who gives a parent's address", async () => {
      const amos: Judge = { ...PARENT, children: [...PARENT.children, child(201, "Ginny")] };
      const { byId, all, click, writes } = await render("admin", [amos]);
      await click(all("data-row")[0]);
      const [cedric, ginny] = all("judge-child");
      expect(cedric!.textContent).toContain("adresse");
      expect(cedric!.querySelector("button")).toBeNull(); // the reference child can't be unlinked
      await click(ginny!.querySelector<HTMLElement>('[data-testid="child-reference"]'));
      await click(byId("child-unlink"));
      expect(writes()).toEqual([
        { method: "PUT", path: "/api/judges/4/reference-child", body: { user_id: 201 } },
        { method: "PUT", path: "/api/judges/4/children/201", body: { status: "dismissed" } },
      ]);
    });

    it("has no address to choose for a member judge", async () => {
      const { byId, all, click } = await render("admin", [MOLLY]);
      await click(all("data-row")[0]);
      expect(all("child-unlink")).toHaveLength(2);
      expect(byId("child-reference")).toBeNull();
    });
  });

  describe("possible children of the judges", () => {
    const text = (element: Element | null | undefined) => element?.textContent.replace(/\s+/g, " ").trim();
    const stored = [
      { judge_id: 1, children: [possible(301, "Percy", "phone"), possible(302, "Bill", "name")] },
      { judge_id: 5, children: [possible(303, "Charlie", "email")] },
    ];

    it("are shown on the judge's row, then linked or dismissed from the panel", async () => {
      const { byId, all, click, writes } = await render("admin", [...JUDGES, MOLLY], { stored });
      expect(all("judge-possible-children").map(text)).toEqual(["2 enfants possibles", "1 enfant possible"]);
      await click(all("data-row").find((row) => row.textContent.includes("POTTER Harry")));
      expect(all("possible-child").map((row) => [text(row.querySelector("a")), text(row.querySelector("[data-match]"))])).toEqual([
        ["WEASLEY Percy", "(même téléphone)"],
        ["WEASLEY Bill", "(même nom)"],
      ]);
      await click(byId("possible-child-link"));
      await click(all("possible-child-dismiss")[1]);
      expect(writes()).toEqual([
        { method: "PUT", path: "/api/judges/1/children/301", body: { status: "linked" } },
        { method: "PUT", path: "/api/judges/1/children/302", body: { status: "dismissed" } },
      ]);
    });

    it("are all reached from the line under the statistics, judges without any link included", async () => {
      const { byId, all, click } = await render("admin", [...JUDGES, MOLLY], { stored });
      expect(text(byId("judges-to-check"))).toBe("2 juges ont des enfants possibles à vérifier");
      await click(byId("judges-to-check"));
      expect(all("judge-to-check").map(text)).toEqual(["POTTER Harry · 2 enfants possibles", "WEASLEY Molly · 1 enfant possible"]);
      await click(all("judge-to-check")[0]);
      expect(byId("judges-to-check-dialog")).toBeNull();
      expect(text(byId("judge-record"))).toBe("POTTER Harry");
    });

    it("leave no line once there is nothing to check", async () => {
      const { byId, all } = await render("admin", [...JUDGES, MOLLY]);
      expect(byId("judges-to-check")).toBeNull();
      expect(all("judge-possible-children")).toEqual([]);
    });

    it("are never asked for by a coach", async () => {
      const { byId, calls } = await render("coach", [...JUDGES, MOLLY], { stored });
      expect(byId("judges-to-check")).toBeNull();
      expect(calls.map((call) => call.path)).not.toContain("/api/judges/child-suggestions");
    });

    it("leave both tables shown when they can't be read", async () => {
      const { names, all } = await render("admin", [...JUDGES, MOLLY], { stored: null });
      expect(names()).toHaveLength(4);
      expect(all("parent-judge-row")).toHaveLength(1);
    });
  });

  describe("children of a parent being added", () => {
    /** Opens the form of Cedric's father, prefilled from the registration. */
    async function addAmos(ofParent: Suggestions["ofParent"]) {
      const page = await render("admin", JUDGES, { ofParent });
      await page.click(page.byId("judge-add"));
      await page.click(page.byId("judge-kind-parent"));
      await page.click(page.all("judge-member").find((m) => m.textContent.includes("Cedric")));
      await page.click(page.all("judge-person")[0]);
      const ticks = () =>
        page.all("parent-child").map((row) => [row.textContent.replace(/\s+/g, " ").trim(), row.querySelector("input")!.checked]);
      return { ...page, ticks };
    }

    it("are ticked when the match is strong, and linked with the judge", async () => {
      const cedric = { ...possible(105, "Cedric", "phone"), last_name: "DIGGORY" };
      const { byId, all, click, ticks, writes, calls } = await addAmos(() => [
        cedric, // the child chosen first: already the judge's
        possible(301, "Percy", "phone"),
        possible(302, "Bill", "name"),
        possible(303, "Charlie", "name"),
      ]);
      expect(calls.at(-1)!.body).toEqual({ last_name: "DIGGORY", first_name: "Amos", phone: "06 12 34 56 78", email: "amos@test.com" });
      expect(ticks()).toEqual([
        ["WEASLEY Percy (même téléphone)", true],
        ["WEASLEY Bill (même nom)", false],
        ["WEASLEY Charlie (même nom)", false],
      ]);
      await click(all("parent-child")[2]!.querySelector("input"));
      await click(byId("parent-save"));
      expect(writes()[0]!.body).toMatchObject({ type: "PARENT", user_id: 105, other_child_ids: [301, 303] });
    });

    it("follow the details typed, the choices already made being kept", async () => {
      const { all, click, type, ticks } = await addAmos(({ phone }) => [
        possible(301, "Percy", "phone"),
        ...(phone === "0700000000" ? [possible(302, "Bill", "phone")] : []),
      ]);
      await click(all("parent-child")[0]!.querySelector("input"));
      expect(ticks()).toEqual([["WEASLEY Percy (même téléphone)", false]]);
      await type("parent-phone", "0700000000");
      await vi.waitFor(() =>
        expect(ticks()).toEqual([
          ["WEASLEY Percy (même téléphone)", false],
          ["WEASLEY Bill (même téléphone)", true],
        ]),
      );
    });
  });
});
