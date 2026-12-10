/* What the Adhérents page (the layout, AdherentsPage.vue) shares with its sub-pages. */
import type { InjectionKey, Ref } from "vue";

export interface AdherentsContext {
  /** State of the open sub-page's data, shown next to the page title (empty when up to date). */
  syncInfo: Ref<string>;
}

export const ADHERENTS_KEY: InjectionKey<AdherentsContext> = Symbol("adherents");
