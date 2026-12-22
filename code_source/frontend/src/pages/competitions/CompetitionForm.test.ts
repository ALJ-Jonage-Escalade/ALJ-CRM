import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CLIENT_KEY } from "../../lib/client";
import type { Judge } from "../adherents/judges";
import CompetitionForm from "./CompetitionForm.vue";
import type { Competition } from "./competitions";

function createMockClient(mockLookup: (id: string) => Promise<unknown>) {
  return {
    GET: vi.fn(async (path: string, options?: { params?: { path?: { id_ffme?: string } } }) => {
      if (path === "/api/competitions/lookup-ffme/{id_ffme}") {
        const id = options?.params?.path?.id_ffme ?? "";
        try {
          const data = await mockLookup(id);
          return { data, error: undefined, response: new Response() };
        } catch (err: unknown) {
          const message = err instanceof Error ? err.message : String(err);
          return { data: undefined, error: { message: message || "Not found" }, response: new Response(null, { status: 404 }) };
        }
      }
      return { data: undefined, error: { message: "Route unknown" }, response: new Response(null, { status: 404 }) };
    }),
    POST: vi.fn(),
    PATCH: vi.fn(),
    DELETE: vi.fn(),
  };
}

describe("CompetitionForm", () => {
  it("places id_ffme before nom in the form layout", () => {
    const wrapper = mount(CompetitionForm, {
      props: { coaches: [], judges: [], busy: false },
      global: {
        provide: {
          [CLIENT_KEY as symbol]: createMockClient(async () => ({})),
        },
      },
    });

    const inputs = wrapper.findAll("input");
    const idIndex = inputs.findIndex((i) => i.attributes("data-testid") === "cf-idffme");
    const nomIndex = inputs.findIndex((i) => i.attributes("data-testid") === "cf-nom");
    expect(idIndex).toBeGreaterThanOrEqual(0);
    expect(nomIndex).toBeGreaterThan(idIndex);
  });

  it("disables lookup button when id_ffme is empty", () => {
    const wrapper = mount(CompetitionForm, {
      props: { coaches: [], judges: [], busy: false },
      global: {
        provide: {
          [CLIENT_KEY as symbol]: createMockClient(async () => ({})),
        },
      },
    });

    const btn = wrapper.get('[data-testid="cf-lookup-btn"]');
    expect((btn.element as HTMLButtonElement).disabled).toBe(true);
  });

  it("fetches competition details and prefills nom, date, lieu, and type", async () => {
    const mockLookup = vi.fn(async (id: string) => ({
      id_ffme: id,
      nom: "Coupe régionale de bloc Cusset Vichy",
      date_competition: "2026-11-07",
      date_fin: "2026-11-07",
      lieu: "CUSSET",
      type: "Bloc",
    }));

    const wrapper = mount(CompetitionForm, {
      props: { coaches: [], judges: [], busy: false },
      global: {
        provide: {
          [CLIENT_KEY as symbol]: createMockClient(mockLookup),
        },
      },
    });

    const idInput = wrapper.get('[data-testid="cf-idffme"]');
    await idInput.setValue("18896");

    const btn = wrapper.get('[data-testid="cf-lookup-btn"]');
    expect((btn.element as HTMLButtonElement).disabled).toBe(false);

    await btn.trigger("click");
    await flushPromises();

    expect(mockLookup).toHaveBeenCalledWith("18896");

    const nomInput = wrapper.get('[data-testid="cf-nom"]');
    expect((nomInput.element as HTMLInputElement).value).toBe("Coupe régionale de bloc Cusset Vichy");

    const dateInput = wrapper.get('[data-testid="cf-date"]');
    expect((dateInput.element as HTMLInputElement).value).toBe("2026-11-07");

    const dateFinInput = wrapper.get('[data-testid="cf-date-fin"]');
    expect((dateFinInput.element as HTMLInputElement).value).toBe("2026-11-07");

    const deadlineInput = wrapper.get('[data-testid="cf-deadline"]');
    expect((deadlineInput.element as HTMLInputElement).value).toBe("2026-10-31");

    await deadlineInput.setValue("2026-10-25");
    expect((deadlineInput.element as HTMLInputElement).value).toBe("2026-10-25");

    const lieuInput = wrapper.get('[data-testid="cf-lieu"]');
    expect((lieuInput.element as HTMLInputElement).value).toBe("CUSSET");

    const typeSelect = wrapper.get('[data-testid="cf-type"]');
    expect((typeSelect.element as HTMLSelectElement).value).toBe("Bloc");

    const successMsg = wrapper.get('[data-testid="cf-lookup-success"]');
    expect(successMsg.text()).toContain("Coupe régionale de bloc Cusset Vichy");
  });

  it("prefills distinct start and end dates for a two-day competition", async () => {
    const mockLookup = vi.fn(async (id: string) => ({
      id_ffme: id,
      nom: "Championnat départemental de bloc Dordogne et Gironde",
      date_competition: "2026-10-31",
      date_fin: "2026-11-01",
      lieu: "PAREMPUYRE",
      type: "Bloc",
    }));

    const wrapper = mount(CompetitionForm, {
      props: { coaches: [], judges: [], busy: false },
      global: {
        provide: {
          [CLIENT_KEY as symbol]: createMockClient(mockLookup),
        },
      },
    });

    await wrapper.get('[data-testid="cf-idffme"]').setValue("18849");
    await wrapper.get('[data-testid="cf-lookup-btn"]').trigger("click");
    await flushPromises();

    expect((wrapper.get('[data-testid="cf-date"]').element as HTMLInputElement).value).toBe("2026-10-31");
    expect((wrapper.get('[data-testid="cf-date-fin"]').element as HTMLInputElement).value).toBe("2026-11-01");
  });

  it("displays an error message when the competition is not found", async () => {
    const mockLookup = vi.fn(async () => {
      throw new Error("Compétition n°99999 introuvable sur MyCompet FFME.");
    });

    const wrapper = mount(CompetitionForm, {
      props: { coaches: [], judges: [], busy: false },
      global: {
        provide: {
          [CLIENT_KEY as symbol]: createMockClient(mockLookup),
        },
      },
    });

    await wrapper.get('[data-testid="cf-idffme"]').setValue("99999");
    await wrapper.get('[data-testid="cf-lookup-btn"]').trigger("click");
    await flushPromises();

    const errorMsg = wrapper.get('[data-testid="cf-lookup-error"]');
    expect(errorMsg.text()).toContain("introuvable sur MyCompet");
  });

  describe("judges", () => {
    const judge = (id: number, lastName: string, discipline: "bloc" | "difficulte"): Judge => ({
      id,
      type: "MEMBER",
      user_id: id,
      child_name: "",
      last_name: lastName,
      first_name: "Harry",
      email: "",
      phone: "",
      licence: "",
      address: "",
      season: "2026-2027",
      season_competition_count: 0,
      last_competition_date: null,
      competitions_by_season: [],
      children: [],
      shares_children_with: [],
      season_children_competition_count: 0,
      children_competitions_by_season: [],
      qualifications: [{ discipline, level: "N1", date: null, expires_on: null, expired: false }],
    });
    const judges = [judge(1, "BLOC", "bloc"), judge(2, "DIFF", "difficulte")];
    const competition: Competition = {
      id: 10,
      nom: "Coupe",
      type: "Bloc",
      participants: [],
      judges: [{ judge_id: 9, type: "MEMBER", last_name: "PARTI", first_name: "Remus" }],
    };
    const mountForm = () =>
      mount(CompetitionForm, {
        props: { competition, coaches: [], judges, busy: false },
        global: { provide: { [CLIENT_KEY as symbol]: createMockClient(async () => ({})) } },
        attachTo: document.body,
      });
    const texts = (id: string) =>
      [...document.querySelectorAll(`[data-testid="${id}"]`)].map((element) => element.textContent.replace(/\s+/g, " ").trim());
    // The options open in a portal, out of the form, when the search field gets the focus
    async function openOptions(): Promise<void> {
      document.querySelector<HTMLInputElement>('[data-testid="cf-judges-search"]')!.focus();
      await flushPromises();
    }

    // jsdom has no layout: Reka UI scrolls the highlighted option into view
    Element.prototype.scrollIntoView = () => undefined;
    afterEach(() => {
      document.body.innerHTML = "";
    });

    it("shows the competition's judges and offers those of the discipline, following a change of discipline", async () => {
      const wrapper = mountForm();
      expect(texts("cf-judges-chip")).toEqual(["PARTI Remus supprimé ✕"]);
      await openOptions();
      expect(texts("cf-judges-option")).toEqual(["✓ PARTI Remus supprimé", "BLOC Harry"]);
      await wrapper.get('[data-testid="cf-type"]').setValue("Difficulté");
      expect(texts("cf-judges-option")).toEqual(["✓ PARTI Remus supprimé", "DIFF Harry"]);
      wrapper.unmount();
    });

    it("sends the chosen judges only when they changed", async () => {
      const wrapper = mountForm();
      await wrapper.get('[data-testid="comp-form"]').trigger("submit");
      document.querySelector<HTMLButtonElement>('[data-testid="cf-judges-remove"]')!.click();
      await openOptions();
      [...document.querySelectorAll<HTMLElement>('[data-testid="cf-judges-option"]')]
        .find((option) => option.textContent.includes("BLOC"))!
        .click();
      await flushPromises();
      await wrapper.get('[data-testid="comp-form"]').trigger("submit");
      expect(wrapper.emitted("save")?.map(([, judgeIds]) => judgeIds)).toEqual([null, [1]]);
      wrapper.unmount();
    });
  });
});

describe("CompetitionForm prices", () => {
  const render = (competition?: Competition) => {
    const wrapper = mount(CompetitionForm, { props: { competition, coaches: [], judges: [], busy: false } });
    const rows = () => wrapper.findAll('[data-testid="cf-custom-price"]');
    return {
      wrapper,
      rows,
      add: () => wrapper.get('[data-testid="cf-add-custom-price"]').trigger("click"),
      save: () => wrapper.get('[data-testid="comp-form"]').trigger("submit"),
      categories: (row: number) =>
        rows()
          [row]!.findAll("label")
          .map((label) => label.text()),
      tick: (row: number, category: string) =>
        rows()
          [row]!.findAll("label")
          .find((label) => label.text() === category)!
          .get("input")
          .setValue(true),
      price: (row: number, price: string) => rows()[row]!.get('[data-testid="cf-custom-price-amount"]').setValue(price),
      saved: () => wrapper.emitted("save")?.at(-1)?.[0],
    };
  };

  it("saves a default price and a custom one for several categories", async () => {
    const form = render();
    await form.wrapper.get('[data-testid="cf-nom"]').setValue("Open");
    expect(form.rows()).toHaveLength(0);
    await form.wrapper.get('[data-testid="cf-prix"]').setValue("15");
    await form.add();
    await form.tick(0, "Sénior");
    await form.tick(0, "Vétéran 1");
    await form.price(0, "25");
    await form.save();
    expect(form.saved()).toMatchObject({ prix: 15, prix_categories: { SENIOR: 25, VETERAN_1: 25 } });
  });

  it("does not offer a category twice, nor another row once all are used", async () => {
    const form = render({ id: 1, nom: "Open", prix: 15, prix_categories: { U11: 12, SENIOR: 25 } });
    expect(form.categories(0)).toEqual(["U11", "U13", "U15", "U17", "U19", "Vétéran 1", "Vétéran 2"]);
    expect(form.categories(1)).toEqual(["U13", "U15", "U17", "U19", "Sénior", "Vétéran 1", "Vétéran 2"]);
    for (const category of ["U13", "U15", "U17", "U19", "Vétéran 1", "Vétéran 2"]) {
      await form.tick(0, category);
    }
    expect(form.categories(1)).toEqual(["Sénior"]);
    expect(form.wrapper.find('[data-testid="cf-add-custom-price"]').exists()).toBe(false);
  });

  it("refuses an incomplete row, then saves without it once removed", async () => {
    const form = render({ id: 1, nom: "Open", prix: 15, prix_categories: { U11: 12, SENIOR: 25 } });
    await form.price(0, "");
    await form.save();
    expect(form.rows()[0]!.get('[data-testid="cf-custom-price-error"]').text()).toBe("Indiquez un prix.");
    expect(form.saved()).toBeUndefined();
    await form.rows()[0]!.get('[data-testid="cf-remove-custom-price"]').trigger("click");
    await form.save();
    expect(form.saved()).toMatchObject({ prix: 15, prix_categories: { SENIOR: 25 } });
  });
});
