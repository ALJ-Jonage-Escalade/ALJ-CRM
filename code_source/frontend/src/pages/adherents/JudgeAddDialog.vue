<script setup lang="ts">
/* Adhérents › Juges: adds a member of the active season to the judges (admin). */
import { computed, inject, ref, watch } from "vue";
import UiButton from "../../components/ui/UiButton.vue";
import UiDialog from "../../components/ui/UiDialog.vue";
import UiDialogActions from "../../components/ui/UiDialogActions.vue";
import { CLIENT_KEY, errorText } from "../../lib/client";
import { normKey } from "../../lib/text";
import { createMembersApi } from "../../services/members";
import { candidates, type Candidate, type Judge } from "./judges";

const props = defineProps<{ judges: readonly Judge[] }>();
const emit = defineEmits<{ add: [member: Candidate]; failed: [message: string] }>();
const open = defineModel<boolean>("open", { required: true });

const membersApi = createMembersApi(inject(CLIENT_KEY)!);
const members = ref<Candidate[] | null>(null);
const search = ref("");
const withDiplomaOnly = ref(false);
const shown = computed(() => {
  const needle = normKey(search.value);
  return (members.value ?? []).filter(
    (m) => (!withDiplomaOnly.value || m.hasJudgeDiploma) && (!needle || normKey(m.name).includes(needle)),
  );
});

watch(open, async (isOpen) => {
  if (!isOpen) {
    return;
  }
  search.value = "";
  withDiplomaOnly.value = false;
  members.value = null;
  try {
    members.value = candidates((await membersApi.list()).members, props.judges);
  } catch (e) {
    emit("failed", `Adhérents illisibles : ${errorText(e)}`);
  }
});
</script>

<template>
  <UiDialog v-model:open="open" title="⚖️ Ajouter un juge" data-testid="judge-add-dialog">
    <label for="judge-member-search" class="mb-1 block text-[11.5px] font-semibold text-slate-500 uppercase">Adhérent de la saison</label>
    <input
      id="judge-member-search"
      v-model="search"
      type="search"
      data-testid="judge-member-search"
      placeholder="Rechercher un nom…"
      class="w-full rounded-lg border border-slate-300 px-2.5 py-2 text-[13px]"
    />
    <label class="mt-2 flex cursor-pointer items-center gap-1.5 text-xs text-slate-600">
      <input v-model="withDiplomaOnly" type="checkbox" data-testid="judge-diploma-only" class="accent-accent" />
      Seulement avec un diplôme de juge
    </label>
    <ul class="mt-2 max-h-72 overflow-y-auto rounded-lg border border-slate-200">
      <li v-if="!members" class="px-2.5 py-2 text-xs text-slate-500">Chargement des adhérents…</li>
      <li v-else-if="!shown.length" class="px-2.5 py-2 text-xs text-slate-500">Aucun adhérent trouvé.</li>
      <li v-for="m in shown" :key="m.user_id">
        <button
          type="button"
          data-testid="judge-member"
          class="w-full cursor-pointer px-2.5 py-1.5 text-left text-[13px] hover:bg-slate-50"
          @click="emit('add', m)"
        >
          {{ m.name }}
        </button>
      </li>
    </ul>
    <UiDialogActions class="mt-4">
      <UiButton variant="muted" @click="open = false">Annuler</UiButton>
    </UiDialogActions>
  </UiDialog>
</template>
