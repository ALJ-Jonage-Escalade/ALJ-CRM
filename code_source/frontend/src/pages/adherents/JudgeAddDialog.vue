<script setup lang="ts">
/* Adhérents › Juges: adds a judge (admin), a member of the active season or the parent of one. For a parent: the child,
   then a person known from their registration or someone else, then the details to check and the other children found. */
import { computed, inject, ref, watch } from "vue";
import UiButton from "../../components/ui/UiButton.vue";
import UiDialog from "../../components/ui/UiDialog.vue";
import UiDialogActions from "../../components/ui/UiDialogActions.vue";
import { CLIENT_KEY, errorText } from "../../lib/client";
import { createMembersApi } from "../../services/members";
import { candidates, personName, type Candidate, type Judge } from "./judges";
import MemberPicker from "./MemberPicker.vue";
import type { Member } from "./members";
import { newParentDraft, suggestedParents, type ParentDraft, type ParentFields, type SuggestedParent } from "./parentJudge";
import ParentChildrenChoice from "./ParentChildrenChoice.vue";
import ParentJudgeForm from "./ParentJudgeForm.vue";

const props = defineProps<{ judges: readonly Judge[]; saving: boolean }>();
const emit = defineEmits<{
  add: [member: Candidate];
  addParent: [childId: number, fields: ParentFields, otherChildIds: number[]];
  failed: [message: string];
}>();
const open = defineModel<boolean>("open", { required: true });

const membersApi = createMembersApi(inject(CLIENT_KEY)!);
const members = ref<Member[] | null>(null);
const kind = ref<Judge["type"]>("MEMBER");
const search = ref("");
const withDiplomaOnly = ref(false);
const child = ref<Candidate | null>(null);
const draft = ref<ParentDraft | null>(null);
const otherChildIds = ref<number[]>([]);

// A child may be a judge, or have another parent who is one
const people = computed(() => {
  if (!members.value) {
    return null;
  }
  const found = candidates(members.value, kind.value === "MEMBER" ? props.judges : []);
  return kind.value === "MEMBER" && withDiplomaOnly.value ? found.filter((m) => m.hasJudgeDiploma) : found;
});
const suggestions = computed(() => suggestedParents((members.value ?? []).filter((m) => m.user_id === child.value?.user_id)));

watch(open, async (isOpen) => {
  if (!isOpen) {
    return;
  }
  kind.value = "MEMBER";
  search.value = "";
  withDiplomaOnly.value = false;
  child.value = null;
  draft.value = null;
  members.value = null;
  try {
    members.value = (await membersApi.list()).members;
  } catch (e) {
    emit("failed", `Adhérents illisibles : ${errorText(e)}`);
  }
});

function choose(member: Candidate): void {
  if (kind.value === "MEMBER") {
    emit("add", member);
  } else {
    child.value = member;
  }
}

function choosePerson(person?: SuggestedParent): void {
  otherChildIds.value = [];
  draft.value = newParentDraft(person);
}

const KINDS = [
  { value: "MEMBER", label: "Adhérent", testId: "judge-kind-member" },
  { value: "PARENT", label: "Parent d'un adhérent", testId: "judge-kind-parent" },
] as const;
const choice = "w-full cursor-pointer px-2.5 py-1.5 text-left text-[13px] hover:bg-slate-50";
</script>

<template>
  <UiDialog v-model:open="open" title="⚖️ Ajouter un juge" :wide="!!draft" data-testid="judge-add-dialog">
    <template v-if="!child">
      <div role="radiogroup" aria-label="Type de juge" class="mb-3 flex gap-4 text-[13px]">
        <label v-for="k in KINDS" :key="k.value" class="flex cursor-pointer items-center gap-1.5">
          <input v-model="kind" type="radio" name="judge-kind" :value="k.value" :data-testid="k.testId" class="accent-accent" />
          {{ k.label }}
        </label>
      </div>
      <MemberPicker
        v-model:search="search"
        :label="kind === 'MEMBER' ? 'Adhérent de la saison' : 'Enfant, adhérent de la saison'"
        :people="people"
        :disabled="saving"
        @choose="choose"
      >
        <label v-if="kind === 'MEMBER'" class="mt-2 flex cursor-pointer items-center gap-1.5 text-xs text-slate-600">
          <input v-model="withDiplomaOnly" type="checkbox" data-testid="judge-diploma-only" class="accent-accent" />
          Seulement avec un diplôme de juge
        </label>
      </MemberPicker>
    </template>

    <template v-else>
      <p class="mb-3 flex items-center justify-between gap-2 text-[13px]">
        <span>
          Parent de
          <b>{{ child.name }}</b>
        </span>
        <UiButton variant="muted" small data-testid="judge-back" @click="draft ? (draft = null) : (child = null)">← Retour</UiButton>
      </p>
      <ParentJudgeForm
        v-if="draft"
        v-model="draft"
        :saving="saving"
        @save="(fields) => child && emit('addParent', child.user_id, fields, otherChildIds)"
        @cancel="open = false"
      >
        <ParentChildrenChoice
          v-model="otherChildIds"
          :draft="draft"
          :child-id="child.user_id"
          @failed="(message) => emit('failed', message)"
        />
      </ParentJudgeForm>
      <ul v-else class="rounded-lg border border-slate-200">
        <li v-for="person in suggestions" :key="personName(person)">
          <button type="button" data-testid="judge-person" :class="choice" @click="choosePerson(person)">{{ personName(person) }}</button>
        </li>
        <li>
          <button type="button" data-testid="judge-person" :class="choice" @click="choosePerson()">Autre personne</button>
        </li>
      </ul>
    </template>

    <UiDialogActions v-if="!draft" class="mt-4">
      <UiButton variant="muted" @click="open = false">Annuler</UiButton>
    </UiDialogActions>
  </UiDialog>
</template>
