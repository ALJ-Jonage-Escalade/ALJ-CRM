<script setup lang="ts">
/* Adhérents › Juges: the details of a parent judge, to add or edit (admin). Checked when submitted: each problem is
   shown under its field, the first one gets the focus, and save is emitted only when there is none. The slot holds what
   the page adds above the buttons. */
import { computed, nextTick, ref } from "vue";
import UiButton from "../../components/ui/UiButton.vue";
import UiDialogActions from "../../components/ui/UiDialogActions.vue";
import { DISCIPLINE_LABEL, DISCIPLINES, LEVEL_LABEL } from "./judges";
import { parentErrors, parentFields, type ParentDraft, type ParentErrors, type ParentField, type ParentFields } from "./parentJudge";

const draft = defineModel<ParentDraft>({ required: true });
defineProps<{ saving: boolean }>();
const emit = defineEmits<{ save: [fields: ParentFields]; cancel: [] }>();

const submitted = ref(false);
const errors = computed<ParentErrors>(() => (submitted.value ? parentErrors(draft.value) : {}));

const root = ref<HTMLFormElement | null>(null);
async function submit(): Promise<void> {
  submitted.value = true;
  const first = Object.keys(errors.value)[0];
  if (!first) {
    emit("save", parentFields(draft.value));
    return;
  }
  await nextTick();
  root.value?.querySelector<HTMLElement>(`#parent-${first}`)?.focus();
}

const TEXT_FIELDS = [
  { name: "last_name", label: "Nom de famille *", type: "text" },
  { name: "first_name", label: "Prénom *", type: "text" },
  { name: "email", label: "✉️ E-mail *", type: "email" },
  { name: "phone", label: "📞 Téléphone", type: "tel" },
  { name: "licence", label: "N° licence FFME", type: "text" },
] as const;

const label = "mb-1 block text-[11.5px] font-semibold text-slate-500 uppercase";
const fieldClass = (error?: string) => [
  "w-full rounded-lg border bg-white px-2.5 py-2 text-[13px]",
  error ? "border-red-500 bg-red-50" : "border-slate-300",
];
const errorOf = (name: string): string | undefined => errors.value[name as ParentField];
const attrs = (name: string) => ({
  id: `parent-${name}`,
  "data-testid": `parent-${name}`,
  "aria-invalid": errorOf(name) ? true : undefined,
  "aria-describedby": errorOf(name) ? `parent-${name}-error` : undefined,
});
</script>

<template>
  <form ref="root" novalidate class="flex flex-col gap-3" data-testid="parent-form" @submit.prevent="submit">
    <div class="grid gap-3 sm:grid-cols-2">
      <div v-for="f in TEXT_FIELDS" :key="f.name">
        <label :for="`parent-${f.name}`" :class="label">{{ f.label }}</label>
        <input
          v-model="draft[f.name]"
          v-bind="attrs(f.name)"
          :type="f.type"
          autocomplete="off"
          :class="[fieldClass(errorOf(f.name)), f.name === 'last_name' && 'uppercase']"
        />
        <p v-if="errorOf(f.name)" :id="`parent-${f.name}-error`" :data-testid="`parent-${f.name}-error`" class="mt-1 text-xs text-red-600">
          {{ errorOf(f.name) }}
        </p>
      </div>
    </div>
    <div v-for="d in DISCIPLINES" :key="d" class="grid gap-3 sm:grid-cols-2">
      <div>
        <label :for="`parent-${d}-level`" :class="label">Juge de {{ DISCIPLINE_LABEL[d] }}</label>
        <select v-model="draft.qualifications[d].level" v-bind="attrs(`${d}-level`)" :class="fieldClass()">
          <option value="">Non</option>
          <option v-for="(text, id) in LEVEL_LABEL" :key="id" :value="id">Niveau {{ text }}</option>
        </select>
      </div>
      <div v-if="draft.qualifications[d].level">
        <label :for="`parent-${d}-date`" :class="label">Obtenu ou renouvelé le *</label>
        <input v-model="draft.qualifications[d].date" v-bind="attrs(`${d}-date`)" type="date" :class="fieldClass(errorOf(`${d}-date`))" />
        <p
          v-if="errorOf(`${d}-date`)"
          :id="`parent-${d}-date-error`"
          :data-testid="`parent-${d}-date-error`"
          class="mt-1 text-xs text-red-600"
        >
          {{ errorOf(`${d}-date`) }}
        </p>
      </div>
    </div>
    <p class="text-xs text-slate-500">L'adresse est celle de la fiche de l'enfant.</p>
    <slot />
    <UiDialogActions>
      <UiButton variant="muted" data-testid="parent-cancel" @click="emit('cancel')">Annuler</UiButton>
      <UiButton type="submit" data-testid="parent-save" :busy="saving && 'Enregistrement…'">💾 Enregistrer</UiButton>
    </UiDialogActions>
  </form>
</template>
