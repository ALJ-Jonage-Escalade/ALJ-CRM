import { fakeAuth } from "../test/harness";
import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createMemoryHistory, createRouter } from "vue-router";
import { AUTH_KEY, type AuthState } from "../composables/auth";
import type { PageId } from "../lib/access";
import type { Role } from "../lib/roles";
import { API_KEY, type ApiFetch } from "../lib/api";
import { CLIENT_KEY, createApiClient } from "../lib/client";
import { STORE_KEY, type OfflineStore } from "../lib/store";
import { SIGN_IN_ERROR_KEY } from "../composables/signIn";
import AppShell from "./AppShell.vue";
import { dialogs } from "../composables/dialogs";

const USER = { uid: "u1", email: "albus@alj-escalade.fr" };
const signedIn = (role: Role): AuthState => ({ status: "signedIn", user: USER, role });

// Attached to the document: jsdom (31+) gives detached elements an empty computed style, which isVisible() reads
enableAutoUnmount(afterEach);

function render(state: AuthState, googleStatus = "ok", page: PageId = "accueil", queued = 0, signInError: string | null = null) {
  const auth = fakeAuth(state);
  const api: ApiFetch = vi.fn(async () => new Response(JSON.stringify({ status: googleStatus })));
  const wrapper = mount(AppShell, {
    attachTo: document.body,
    props: { page, title: "Titre" },
    slots: { default: '<p id="page-body">contenu</p>' },
    global: {
      provide: {
        [AUTH_KEY]: auth,
        [API_KEY]: api,
        [CLIENT_KEY]: createApiClient(api, "http://alj.test"),
        [STORE_KEY]: storeWith(queued),
        [SIGN_IN_ERROR_KEY]: ref(signInError),
      },
      stubs: { VersionBadge: true },
    },
  });
  return { wrapper, auth, api };
}

/** A store holding `n` changes made offline for the user. */
function storeWith(n: number): OfflineStore {
  const queued = vi.fn(async (uid: string | null) => (uid === USER.uid ? Array.from({ length: n }, (_, i) => ({ key: String(i) })) : []));
  return { queued } as unknown as OfflineStore;
}

describe("AppShell", () => {
  it("asks before a logout that would lose changes made offline", async () => {
    const confirm = vi.spyOn(dialogs, "confirm").mockResolvedValue(false);
    const { wrapper, auth } = render({ status: "signedIn", user: USER, role: "coach" }, "ok", "accueil", 2);
    await wrapper.find("#logout-btn").trigger("click");
    await flushPromises();
    expect(confirm).toHaveBeenCalledWith(
      expect.objectContaining({ message: "2 modifications faites hors ligne pas encore envoyées seront perdues. Se déconnecter ?" }),
    );
    expect(auth.logout).not.toHaveBeenCalled();
    confirm.mockResolvedValue(true);
    await wrapper.find("#logout-btn").trigger("click");
    await flushPromises();
    expect(auth.logout).toHaveBeenCalledOnce();
    confirm.mockRestore();
  });

  it("signs out at once with nothing waiting", async () => {
    const confirm = vi.spyOn(dialogs, "confirm");
    const { wrapper, auth } = render({ status: "signedIn", user: USER, role: "coach" });
    await wrapper.find("#logout-btn").trigger("click");
    await flushPromises();
    expect(confirm).not.toHaveBeenCalled();
    expect(auth.logout).toHaveBeenCalledOnce();
  });

  it("shows only a full-screen splash while the session loads", () => {
    const { wrapper } = render({ status: "loading" });
    expect(wrapper.find("#session-check").text()).toBe("Vérification de la connexion…");
    expect(wrapper.find("nav").exists()).toBe(false);
    expect(wrapper.find("#gate").exists()).toBe(false);
    expect(wrapper.find("#content").exists()).toBe(false);
  });

  it("asks a signed-out visitor to sign in, full screen", async () => {
    const { wrapper, auth } = render({ status: "signedOut" });
    expect(wrapper.find("#login-screen").exists()).toBe(true);
    expect(wrapper.find("nav").exists()).toBe(false);
    expect(wrapper.find("header").exists()).toBe(false);
    expect(wrapper.find("#who").exists()).toBe(false);
    expect(wrapper.find("#logout-btn").exists()).toBe(false);
    expect(wrapper.find("#content").exists()).toBe(false);
    expect(wrapper.find('[data-testid="sign-in-error"]').exists()).toBe(false);
    await wrapper.find("#gate-login").trigger("click");
    expect(auth.login).toHaveBeenCalledOnce();
  });

  it("explains a failed Google sign-in on the gate", () => {
    const { wrapper } = render({ status: "signedOut" }, "ok", "competitions", 0, "Connexion Google annulée.");
    expect(wrapper.find('[data-testid="sign-in-error"]').text()).toContain("Connexion Google annulée.");
  });

  it.each(["admin", "coach"] as const)("renders the page for %s", async (role) => {
    const { wrapper } = render({ status: "signedIn", user: USER, role });
    expect(wrapper.find("#page-body").exists()).toBe(true);
    expect(wrapper.find("#gate").exists()).toBe(false);
    expect(wrapper.find("#who").text()).toContain(USER.email);
    await flushPromises();
    expect(wrapper.find("#google-auth-warning").isVisible()).toBe(false);
  });

  it.each(["readonly", null] as const)("refuses the office to %s, full screen", async (role) => {
    const { wrapper, auth, api } = render({ status: "signedIn", user: USER, role });
    expect(wrapper.find("#gate").text()).toContain("Accès réservé");
    expect(wrapper.find('[data-testid="gate-account"]').text()).toBe(USER.email);
    // Without any role: access is by invitation only
    expect(wrapper.find('[data-testid="gate-not-invited"]').exists()).toBe(role === null);
    expect(wrapper.find('[data-testid="gate-invitation-expired"]').exists()).toBe(false);
    // Read-only accounts may still open the competitions: the gate links to them
    expect(wrapper.findAll('[data-testid="gate-pages"] a').map((link) => link.attributes("data-page"))).toEqual(
      role === "readonly" ? ["competitions"] : [],
    );
    expect(wrapper.find("nav").exists()).toBe(false);
    expect(wrapper.find("#content").exists()).toBe(false);
    await wrapper.find("#gate-logout").trigger("click");
    await flushPromises();
    expect(auth.logout).toHaveBeenCalledOnce();
    expect(api).not.toHaveBeenCalled(); // no club data asked for a non-staff account
  });

  it("tells an invited person their invitation expired", () => {
    const { wrapper } = render({ status: "signedIn", user: USER, role: null, invitationExpiredAt: "2026-11-06T09:00:00+00:00" });
    expect(wrapper.find('[data-testid="gate-invitation-expired"]').text()).toContain("a expiré le 06/11/2026");
    expect(wrapper.find('[data-testid="gate-not-invited"]').exists()).toBe(false);
  });

  it("keeps the menu offline, towards the pages readable offline", async () => {
    const { wrapper, auth } = render({ status: "error", user: USER, message: "Serveur injoignable", offline: true });
    expect(wrapper.find("#gate").text()).toContain("Serveur injoignable");
    expect(wrapper.find('[data-testid="offline-pages"]').exists()).toBe(true);
    expect(wrapper.findAll("nav a")).toHaveLength(9);
    expect(wrapper.find("#content").exists()).toBe(false);
    expect(wrapper.find("#logout-btn").exists()).toBe(true);
    await wrapper.find("#gate-retry").trigger("click");
    expect(auth.retry).toHaveBeenCalledOnce();
  });

  it("offers a retry and a logout, full screen, when the server refused the role", async () => {
    const { wrapper, auth } = render({ status: "error", user: USER, message: "Session refusée par le serveur", offline: false });
    expect(wrapper.find("#gate").text()).toContain("Session refusée par le serveur");
    expect(wrapper.find("nav").exists()).toBe(false);
    expect(wrapper.find('[data-testid="offline-pages"]').exists()).toBe(false);
    await wrapper.find("#gate-retry").trigger("click");
    expect(auth.retry).toHaveBeenCalledOnce();
    await wrapper.find("#gate-logout").trigger("click");
    await flushPromises();
    expect(auth.logout).toHaveBeenCalledOnce();
  });

  it("shows a page readable offline when only the network is missing", async () => {
    const offline: AuthState = { status: "error", user: USER, message: "Serveur injoignable", offline: true };
    const { wrapper, api } = render(offline, "ok", "annuaire");
    expect(wrapper.find("#page-body").exists()).toBe(true);
    expect(wrapper.find("#offline-notice").exists()).toBe(true);
    expect(wrapper.find("#gate").exists()).toBe(false);
    await flushPromises();
    expect(api).not.toHaveBeenCalled();

    const refused = render({ ...offline, offline: false }, "ok", "annuaire");
    expect(refused.wrapper.find("#gate").exists()).toBe(true);
    expect(refused.wrapper.find("#page-body").exists()).toBe(false);
  });

  it("warns staff when the club's Google token has expired", async () => {
    const { wrapper, api } = render({ status: "signedIn", user: USER, role: "admin" }, "expired");
    await flushPromises();
    expect(api).toHaveBeenCalledWith("http://alj.test/api/auth/google/status", expect.anything());
    expect(wrapper.find("#google-auth-warning").isVisible()).toBe(true);
  });

  it("lets an admin renew the expired Google token through the signed login request", async () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const { wrapper, api } = render({ status: "signedIn", user: USER, role: "admin" }, "expired");
    await flushPromises();
    vi.mocked(api).mockResolvedValueOnce(new Response(JSON.stringify({ status: "success", url: "https://accounts.google.com/x" })));
    await wrapper.find('[data-testid="google-renew"]').trigger("click");
    await flushPromises();
    expect(api).toHaveBeenLastCalledWith("http://alj.test/api/auth/google/login", expect.objectContaining({ method: "POST" }));
    expect(open).toHaveBeenCalledWith("https://accounts.google.com/x", "_self");
    open.mockRestore();
  });

  it("shows why the renewal could not start, without leaving the page", async () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const { wrapper, api } = render({ status: "signedIn", user: USER, role: "admin" }, "expired");
    await flushPromises();
    vi.mocked(api).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await wrapper.find('[data-testid="google-renew"]').trigger("click");
    await flushPromises();
    expect(wrapper.find('[data-testid="google-renew-error"]').exists()).toBe(true);
    expect(open).not.toHaveBeenCalled();
    open.mockRestore();
  });

  it("tells a coach to ask an admin to renew the Google token", async () => {
    const { wrapper } = render({ status: "signedIn", user: USER, role: "coach" }, "expired");
    await flushPromises();
    expect(wrapper.find("#google-auth-warning").isVisible()).toBe(true);
    expect(wrapper.find('[data-testid="google-renew"]').exists()).toBe(false);
    expect(wrapper.find("#google-auth-warning").text()).toContain("Prévenez un administrateur");
  });

  it("marks the current page in the navigation", () => {
    const { wrapper } = render({ status: "error", user: USER, message: "Serveur injoignable", offline: true });
    expect(wrapper.find('nav a[data-page="accueil"]').attributes("aria-current")).toBe("page");
    expect(wrapper.find('nav a[data-page="adherents"]').attributes("aria-current")).toBeUndefined();
    expect(wrapper.findAll("nav a")).toHaveLength(9);
  });

  it("opens the phone menu with its button and closes it on a tap outside", async () => {
    const { wrapper } = render(signedIn("coach"));
    const toggle = wrapper.find("#menu-toggle");
    expect(toggle.attributes("aria-expanded")).toBe("false");
    expect(wrapper.find("#menu-panel").classes()).toEqual(expect.arrayContaining(["hidden", "md:flex"]));
    await toggle.trigger("click");
    expect(toggle.attributes("aria-expanded")).toBe("true");
    expect(wrapper.find("#menu-panel").classes()).not.toContain("hidden");
    expect(wrapper.find("#menu-panel #logout-btn").exists()).toBe(true);
    await wrapper.find("[data-testid='menu-backdrop']").trigger("click");
    expect(toggle.attributes("aria-expanded")).toBe("false");
  });

  it("lists the office pages on a computer only, and the directory and Compétitions on a phone", () => {
    const { wrapper } = render({ status: "signedIn", user: USER, role: "coach" });
    expect(wrapper.find('nav a[data-page="adherents"]').classes()).toEqual(expect.arrayContaining(["hidden", "md:flex"]));
    expect(wrapper.find('nav a[data-page="annuaire"]').classes()).toEqual(expect.arrayContaining(["flex", "md:hidden"]));
    expect(wrapper.find('nav a[data-page="planning"]').classes()).toEqual(expect.arrayContaining(["hidden", "md:flex"]));
    expect(wrapper.find('nav a[data-page="competitions"]').classes()).not.toContain("hidden");
  });

  it.each([
    ["admin", 9],
    ["coach", 6],
    ["readonly", 1],
    [null, 0],
  ] as const)("lists the pages %s may open", (role, count) => {
    // On Compétitions, open to every role (elsewhere a read-only account gets the full-screen gate, without the menu)
    const { wrapper } = render({ status: "signedIn", user: USER, role }, "ok", "competitions");
    expect(wrapper.findAll("nav a[data-page]")).toHaveLength(count);
  });

  it("hides the admin pages from a coach", () => {
    const { wrapper } = render({ status: "signedIn", user: USER, role: "coach" });
    expect(wrapper.find('nav a[data-page="parametres"]').exists()).toBe(false);
    expect(wrapper.find('nav a[data-page="communications"]').exists()).toBe(false);
    expect(wrapper.find('nav a[data-page="administration"]').exists()).toBe(false);
  });

  it("keeps an admin page from a coach", async () => {
    const { wrapper, api } = render({ status: "signedIn", user: USER, role: "coach" }, "ok", "parametres");
    expect(wrapper.find("#gate").text()).toContain("Réservé aux administrateurs");
    expect(wrapper.find("#content").exists()).toBe(false);
    await flushPromises();
    expect(api).toHaveBeenCalledOnce(); // the shell's Google token check only, nothing for the page
  });

  it("renders an admin page for an admin", () => {
    const { wrapper } = render({ status: "signedIn", user: USER, role: "admin" }, "ok", "parametres");
    expect(wrapper.find("#page-body").exists()).toBe(true);
    expect(wrapper.find("#gate").exists()).toBe(false);
  });
});

describe("AppShell sub-menu", () => {
  const offline: AuthState = { status: "error", user: USER, message: "x", offline: true };

  /** The competitions page on one of its sub-pages, with a router (sent back to the index route). */
  async function renderSub(
    state: AuthState,
    sub: string,
    staffCopy: boolean | null = false,
    path = `/bureau/competitions/${sub}`,
    page: PageId = "competitions",
  ) {
    const router = createRouter({ history: createMemoryHistory(), routes: [{ path: "/:any(.*)*", component: { render: () => null } }] });
    await router.push(path);
    const auth = fakeAuth(state);
    const api: ApiFetch = vi.fn(async () => new Response(JSON.stringify({ status: "ok" })));
    const wrapper = mount(AppShell, {
      props: { page, title: "Compétitions", sub, staffCopy },
      slots: { default: '<p id="page-body">contenu</p>' },
      global: {
        plugins: [router],
        provide: {
          [AUTH_KEY]: auth,
          [API_KEY]: api,
          [CLIENT_KEY]: createApiClient(api, "http://alj.test"),
          [STORE_KEY]: storeWith(0),
          [SIGN_IN_ERROR_KEY]: ref(null),
        },
        stubs: { VersionBadge: true },
      },
    });
    await flushPromises();
    const entries = (variant: string) =>
      wrapper
        .findAll(`[data-testid="subnav-${variant}"] [data-testid]`)
        .map((e) => e.attributes("data-testid")!.replace(`sub-${variant}-`, ""));
    return { wrapper, router, entries };
  }

  it("lists the sub-pages under the open page in the side menu, the open one current, without a strip on Compétitions", async () => {
    const { wrapper, entries } = await renderSub(signedIn("coach"), "bilan");
    expect(entries("side")).toEqual(["competitions", "helloasso", "bilan", "coachs"]);
    expect(wrapper.find('[data-testid="subnav-strip"]').exists()).toBe(false); // phones: the main page only
    expect(wrapper.find('[data-testid="sub-side-bilan"]').attributes("aria-current")).toBe("page");
    expect(wrapper.find('nav a[data-page="competitions"]').attributes("aria-current")).toBe("true");
    expect(wrapper.find("h1").text()).toBe("Bilan");
    expect(document.title).toBe("Bilan · Compétitions — ALJ Escalade");
    expect(wrapper.find("#page-body").exists()).toBe(true);
  });

  it("lists the sub-pages of an office page as a strip for phones too", async () => {
    const { entries } = await renderSub(signedIn("coach"), "tableau", false, "/bureau/planning/tableau", "planning");
    expect(entries("strip")).toEqual(["semaine", "tableau"]);
  });

  it("lists the only sub-page of a page that has a single one", async () => {
    const { wrapper, entries } = await renderSub(signedIn("admin"), "acces", false, "/bureau/administration", "administration");
    expect(entries("side")).toEqual(["acces"]);
    expect(wrapper.find('[data-testid="sub-side-acces"]').attributes("aria-current")).toBe("page");
  });

  it("shows no sub-menu to a role seeing a single one of several sub-pages", async () => {
    const { wrapper } = await renderSub(signedIn("readonly"), "competitions", false, "/bureau/competitions");
    expect(wrapper.find('[data-testid^="subnav-"]').exists()).toBe(false);
    expect(wrapper.find('nav a[data-page="competitions"]').attributes("aria-current")).toBe("page");
    expect(wrapper.find("h1").text()).toBe("Compétitions");
  });

  it("sends a role back to the index route from a sub-page it may not open, and says why", async () => {
    const { wrapper, router } = await renderSub(signedIn("readonly"), "bilan");
    expect(router.currentRoute.value.fullPath).toBe("/bureau/competitions?reserve=bilan");
    expect(wrapper.find("#page-body").exists()).toBe(false);
    await wrapper.setProps({ sub: "competitions" });
    expect(wrapper.find("#refused-page").text()).toBe("⛔ La page Bilan est réservée aux coachs et administrateurs.");
  });

  it("offline on a coach's device, keeps the online-only sub-pages listed but disabled", async () => {
    const { wrapper, entries } = await renderSub(offline, "bilan", true);
    expect(entries("side")).toEqual(["competitions", "helloasso", "bilan", "coachs"]);
    const helloasso = wrapper.find('[data-testid="sub-side-helloasso"]');
    expect(helloasso.element.tagName).toBe("SPAN");
    expect(helloasso.attributes("aria-disabled")).toBe("true");
    expect(wrapper.find("#page-body").exists()).toBe(true);
  });

  it("offline, sends back from an online-only sub-page", async () => {
    const { wrapper, router } = await renderSub(offline, "helloasso", true);
    expect(router.currentRoute.value.fullPath).toBe("/bureau/competitions?reserve=helloasso");
    await wrapper.setProps({ sub: "competitions" });
    expect(wrapper.find("#refused-page").text()).toBe("📴 La page HelloAsso n'est consultable qu'en ligne.");
  });

  it("offline on another device, shows no sub-menu and keeps the coaches' sub-pages closed", async () => {
    const { wrapper, router } = await renderSub(offline, "bilan", false);
    expect(wrapper.find('[data-testid^="subnav-"]').exists()).toBe(false);
    expect(router.currentRoute.value.fullPath).toBe("/bureau/competitions?reserve=bilan");
  });

  it("waits for the device's copy before deciding offline", async () => {
    const { wrapper, router } = await renderSub(offline, "bilan", null);
    expect(router.currentRoute.value.fullPath).toBe("/bureau/competitions/bilan");
    expect(wrapper.find("#page-body").exists()).toBe(false);
    await wrapper.setProps({ staffCopy: true });
    expect(wrapper.find("#page-body").exists()).toBe(true);
  });
});
