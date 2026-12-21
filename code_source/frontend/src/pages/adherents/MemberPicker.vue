<script setup lang="ts">
/* Adhérents › Juges: search of a member by name, one click to choose them. The slot holds extra filters, applied by the
   page to `people` (null while loading). */
import { computed } from "vue";
import { normKey } from "../../lib/text";
import type { Candidate } from "./judges";

const props = defineProps<{ label: string; people: readonly Candidate[] | null; disabled: boolean }>();
const emit = defineEmits<{ choose: [member: Candidate] }>();
const search = defineModel<string>("search", { required: true });

const shown = computed(() => (props.people ?? []).filter((m) => normKey(m.name).includes(normKey(search.value))));
</script>

<template>
  <div>
    <label for="judge-member-search" class="mb-1 block text-[11.5px] font-semibold text-slate-500 uppercase">{{ label }}</label>
    <input
      id="judge-member-search"
      v-model="search"
      type="search"
      data-testid="judge-member-search"
      placeholder="Rechercher un nom…"
      class="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-[13px]"
    />
    <slot />
    <ul class="mt-2 max-h-72 overflow-y-auto rounded-lg border border-slate-200">
      <li v-if="!people" class="px-2.5 py-2 text-xs text-slate-500">Chargement des adhérents…</li>
      <li v-else-if="!shown.length" class="px-2.5 py-2 text-xs text-slate-500">Aucun adhérent trouvé.</li>
      <li v-for="m in shown" :key="m.user_id">
        <button
          type="button"
          data-testid="judge-member"
          :disabled="disabled"
          class="w-full cursor-pointer px-2.5 py-1.5 text-left text-[13px] hover:bg-slate-50"
          @click="emit('choose', m)"
        >
          {{ m.name }}
        </button>
      </li>
    </ul>
  </div>
</template>
