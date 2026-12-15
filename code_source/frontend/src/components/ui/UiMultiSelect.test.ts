import { flushPromises, mount, type VueWrapper } from "@vue/test-utils";
import { afterEach, describe, expect, it } from "vitest";
import { defineComponent, h, ref } from "vue";
import UiMultiSelect, { type MultiSelectOption } from "./UiMultiSelect.vue";

const all = (id: string): HTMLElement[] => [...document.querySelectorAll<HTMLElement>(`[data-testid="${id}"]`)];
const texts = (id: string): string[] => all(id).map((element) => element.textContent.replace(/\s+/g, " ").trim());

const OPTIONS: MultiSelectOption[] = [
  { value: 9, label: "LUPIN Remus", note: "supprimé" },
  { value: 1, label: "POTTER Harry" },
  { value: 2, label: "GRANGER Hermione" },
  { value: 3, label: "WEASLEY Ron" },
];

let host: VueWrapper | undefined;
const selected = ref<number[]>([]);

function render(initial: number[]): void {
  selected.value = [...initial];
  const Page = defineComponent(
    () => () =>
      h(UiMultiSelect, {
        options: OPTIONS,
        modelValue: selected.value,
        "onUpdate:modelValue": (value: number[]) => (selected.value = value),
        placeholder: "Rechercher un juge…",
        empty: "Aucun juge",
        "data-testid": "judges",
      }),
  );
  host = mount(Page, { attachTo: document.body });
}

async function search(text: string): Promise<void> {
  const input = document.querySelector<HTMLInputElement>('[data-testid="judges-search"]')!;
  input.focus();
  input.value = text;
  input.dispatchEvent(new Event("input", { bubbles: true }));
  await flushPromises();
}

// jsdom has no layout: Reka UI scrolls the highlighted option into view
Element.prototype.scrollIntoView = () => undefined;

afterEach(() => {
  host?.unmount();
  document.body.innerHTML = "";
});

describe("UiMultiSelect", () => {
  it("shows the chosen options as chips, in the order of the options, with their note", () => {
    render([1, 9]);
    expect(texts("judges-chip")).toEqual(["LUPIN Remus supprimé ✕", "POTTER Harry ✕"]);
  });

  it("takes an option off with its chip's cross", async () => {
    render([1, 9]);
    all("judges-remove")[0]!.click();
    await flushPromises();
    expect(selected.value).toEqual([1]);
  });

  it("lists the options matching the search and adds the one chosen", async () => {
    render([1]);
    await search("gran");
    expect(texts("judges-option")).toEqual(["GRANGER Hermione"]);
    all("judges-option")[0]!.click();
    await flushPromises();
    expect(selected.value).toEqual([1, 2]);
  });
});
