<script setup lang="ts">
/* Adhérents › Juges: links a member of the active season to a judge as their child (admin). */
import { computed, inject, ref, watch } from "vue";
import UiButton from "../../components/ui/UiButton.vue";
import UiDialog from "../../components/ui/UiDialog.vue";
import UiDialogActions from "../../components/ui/UiDialogActions.vue";
import { CLIENT_KEY, errorText } from "../../lib/client";
import { createMembersApi } from "../../services/members";
import { childCandidates, personName, type Candidate, type Judge } from "./judges";
import MemberPicker from "./MemberPicker.vue";
import type { Member } from "./members";

const props = defineProps<{ judge: Judge; saving: boolean }>();
const emit = defineEmits<{ choose: [member: Candidate]; failed: [message: string] }>();
const open = defineModel<boolean>("open", { required: true });

const membersApi = createMembersApi(inject(CLIENT_KEY)!);
const members = ref<Member[] | null>(null);
const search = ref("");
const people = computed(() => members.value && childCandidates(members.value, props.judge));

watch(open, async (isOpen) => {
  if (!isOpen) {
    return;
  }
  search.value = "";
  members.value = null;
  try {
    members.value = (await membersApi.list()).members;
  } catch (e) {
    emit("failed", `Adhérents illisibles : ${errorText(e)}`);
  }
});
</script>

<template>
  <UiDialog v-model:open="open" :title="`Ajouter un enfant de ${personName(judge)}`" data-testid="judge-child-dialog">
    <MemberPicker
      v-model:search="search"
      label="Enfant, adhérent de la saison"
      :people="people"
      :disabled="saving"
      @choose="(member) => emit('choose', member)"
    />
    <UiDialogActions class="mt-4">
      <UiButton variant="muted" @click="open = false">Annuler</UiButton>
    </UiDialogActions>
  </UiDialog>
</template>
