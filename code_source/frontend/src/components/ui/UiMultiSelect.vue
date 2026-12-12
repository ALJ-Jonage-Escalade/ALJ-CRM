<script setup lang="ts">
/* Several values picked from a long list: the chosen ones as chips (✕ takes one off), a search field that opens the
   matching options (accents and case ignored). Reka UI's Combobox brings the keyboard (arrows, Enter, Escape) and
   closes on a click outside. The model follows the order of the options. */
import { ComboboxAnchor, ComboboxContent, ComboboxInput, ComboboxItem, ComboboxPortal, ComboboxRoot, ComboboxViewport } from "reka-ui";
import { computed, ref } from "vue";
import { normKey } from "../../lib/text";

export interface MultiSelectOption {
  value: number;
  label: string;
  /** Shown next to the label (a warning). */
  note?: string;
}

// Attributes (data-testid) name the parts: `<id>-chip`, `<id>-remove`, `<id>-search`, `<id>-option`
defineOptions({ inheritAttrs: false });
const props = defineProps<{
  options: readonly MultiSelectOption[];
  placeholder: string;
  empty: string;
  /** Of the search field, for its <label for>. */
  inputId?: string;
  dataTestid?: string;
}>();
const model = defineModel<number[]>({ required: true });

const searchTerm = ref("");
const ordered = (values: readonly number[]): number[] => props.options.map((o) => o.value).filter((value) => values.includes(value));
const chosen = computed(() => props.options.filter((option) => model.value.includes(option.value)));
const matching = computed(() => {
  const needle = normKey(searchTerm.value);
  return props.options.filter((option) => !needle || normKey(option.label).includes(needle));
});
const picked = computed({
  get: () => model.value,
  set: (values: number[]) => (model.value = ordered(values)),
});
const testId = (part: string): string | undefined => (props.dataTestid ? `${props.dataTestid}-${part}` : undefined);

function remove(value: number): void {
  model.value = model.value.filter((v) => v !== value);
}
</script>

<template>
  <div :data-testid="dataTestid" class="flex flex-col gap-1.5">
    <div v-if="chosen.length" class="flex flex-wrap gap-1.5">
      <span
        v-for="option in chosen"
        :key="option.value"
        :data-testid="testId('chip')"
        class="flex items-center gap-1 rounded-md border border-slate-200 bg-white py-0.5 pr-1 pl-2 text-[13px]"
      >
        {{ option.label }}
        <span v-if="option.note" class="text-xs font-semibold text-amber-700">{{ option.note }}</span>
        <button
          type="button"
          :data-testid="testId('remove')"
          :aria-label="`Retirer ${option.label}`"
          class="cursor-pointer rounded px-1 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
          @click="remove(option.value)"
        >
          ✕
        </button>
      </span>
    </div>
    <ComboboxRoot v-model="picked" multiple ignore-filter open-on-focus :reset-search-term-on-select="false">
      <ComboboxAnchor class="w-full">
        <ComboboxInput
          :id="inputId"
          v-model="searchTerm"
          :data-testid="testId('search')"
          :placeholder="placeholder"
          class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-[13px]"
        />
      </ComboboxAnchor>
      <ComboboxPortal>
        <ComboboxContent
          position="popper"
          :side-offset="4"
          class="z-50 max-h-64 w-(--reka-combobox-trigger-width) overflow-hidden rounded-lg border border-slate-200 bg-white shadow-lg"
        >
          <ComboboxViewport class="max-h-64 overflow-y-auto py-1">
            <p v-if="!matching.length" class="px-3 py-1.5 text-xs text-slate-500">{{ empty }}</p>
            <ComboboxItem
              v-for="option in matching"
              :key="option.value"
              :value="option.value"
              :text-value="option.label"
              :data-testid="testId('option')"
              class="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-[13px] data-highlighted:bg-slate-100"
            >
              <span class="w-3 text-accent">{{ model.includes(option.value) ? "✓" : "" }}</span>
              {{ option.label }}
              <span v-if="option.note" class="text-xs font-semibold text-amber-700">{{ option.note }}</span>
            </ComboboxItem>
          </ComboboxViewport>
        </ComboboxContent>
      </ComboboxPortal>
    </ComboboxRoot>
  </div>
</template>
