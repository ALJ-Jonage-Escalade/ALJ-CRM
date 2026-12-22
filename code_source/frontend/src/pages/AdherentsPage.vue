<script setup lang="ts">
/* Adhérents (coaches and admins): the layout of its sub-pages, Liste (the members of a season and their record) and
   Juges (the competition judges). Online only: nothing of it is kept on the device. */
import { computed, provide, ref } from "vue";
import { RouterView, useRoute } from "vue-router";
import AppShell from "../components/AppShell.vue";
import { ADHERENTS_KEY } from "./adherents/context";

const route = useRoute();
// The open sub-page (router.ts): its id, as AppShell lists it
const sub = computed(() => route.meta.sub ?? "liste");

const syncInfo = ref("");
provide(ADHERENTS_KEY, { syncInfo });
</script>

<template>
  <AppShell page="adherents" title="Adhérents" :sub="sub" :sync="syncInfo">
    <RouterView />
  </AppShell>
</template>
