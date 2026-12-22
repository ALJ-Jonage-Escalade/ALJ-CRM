<script setup lang="ts">
/* Adhérents › Juges: the other children of a parent being added, found from the name, phone and e-mail typed
   (plans/parent-judge-statistics.md). Strong matches start ticked; what the admin ticks or unticks stays as the details
   change. The children ticked are linked when the judge is saved. */
import { computed, inject, ref, watch } from "vue";
import { CLIENT_KEY, errorText } from "../../lib/client";
import { createJudgesApi } from "../../services/judges";
import { isStrongMatch, matchLabel, personName, type SuggestedChild } from "./judges";
import type { ParentDraft } from "./parentJudge";

/** childId: the child chosen first, already the judge's. */
const props = defineProps<{ draft: ParentDraft; childId: number }>();
const emit = defineEmits<{ failed: [message: string] }>();
const tickedIds = defineModel<number[]>({ required: true });

const TYPING_PAUSE_MS = 400;
const judgesApi = createJudgesApi(inject(CLIENT_KEY)!);
const found = ref<SuggestedChild[]>([]);
const choices = ref(new Map<number, boolean>());

const children = computed(() =>
  found.value
    .filter((child) => child.user_id !== props.childId)
    .map((child) => ({ ...child, ticked: choices.value.get(child.user_id) ?? isStrongMatch(child) })),
);
watch(children, (shown) => (tickedIds.value = shown.filter((child) => child.ticked).map((child) => child.user_id)));

const identity = computed(() => {
  const { last_name, first_name, phone, email } = props.draft;
  return { last_name, first_name, phone, email };
});
watch(
  identity,
  (details, previous, onCleanup) => {
    let outdated = false;
    const search = async (): Promise<void> => {
      try {
        const answer = await judgesApi.suggestChildren(details);
        if (!outdated) {
          found.value = answer.children;
        }
      } catch (e) {
        if (!outdated) {
          emit("failed", `Enfants possibles illisibles : ${errorText(e)}`);
        }
      }
    };
    const timer = setTimeout(() => void search(), previous ? TYPING_PAUSE_MS : 0);
    onCleanup(() => {
      outdated = true;
      clearTimeout(timer);
    });
  },
  { immediate: true },
);
</script>

<template>
  <fieldset v-if="children.length" data-testid="parent-children">
    <legend class="mb-1 text-[11.5px] font-semibold text-slate-500 uppercase">Autres enfants possibles</legend>
    <label
      v-for="child in children"
      :key="child.user_id"
      class="flex cursor-pointer items-center gap-1.5 text-[13px]"
      data-testid="parent-child"
    >
      <input type="checkbox" class="accent-accent" :checked="child.ticked" @change="choices.set(child.user_id, !child.ticked)" />
      {{ personName(child) }}
      <span class="text-slate-500">({{ matchLabel(child) }})</span>
    </label>
    <p class="mt-1 text-xs text-slate-500">Les enfants cochés seront liés au juge.</p>
  </fieldset>
</template>
