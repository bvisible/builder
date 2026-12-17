<!-- //// Neoffice — added file (no upstream equivalent): the Menus screen. The menus of the site at the left, the tree
//// of the one chosen in the middle (drag an entry, or move it with its own menu), its preview and direct link. -->
<template>
	<div class="nse-menus">
		<p v-if="problem" class="nse-problem" role="alert">{{ problem }}</p>
		<p v-if="!overview" class="nse-wait">{{ __("Loading…") }}</p>

		<template v-else>
			<div class="nse-toolbar">
				<select
					v-if="overview.sites.length > 1"
					class="nse-input nse-site"
					:aria-label="__('Site')"
					:value="overview.site"
					@change="choose(($event.target as HTMLSelectElement).value)">
					<option v-for="site in overview.sites" :key="site.name" :value="site.name">{{ site.label }}</option>
				</select>
				<a class="nse-button" href="/" target="_blank" rel="noopener">
					{{ __("See the site") }}
					<Icon name="external" />
				</a>
				<button type="button" class="nse-button nse-button-ink" @click="naming = true">
					<Icon name="plus" />
					{{ __("Create a menu") }}
				</button>
			</div>

			<div class="nse-columns">
				<nav class="nse-list" :aria-label="__('Menus')">
					<button
						v-for="item in overview.menus"
						:key="item.name"
						type="button"
						class="nse-card"
						:aria-current="item.name === menu?.name ? 'true' : undefined"
						@click="navigate(pathFor('menus', item.name))">
						<strong>{{ item.title }}</strong>
						<span>{{ placeOf(item) }}</span>
					</button>
					<form v-if="naming" class="nse-card" @submit.prevent="create">
						<input
							v-model="newName"
							class="nse-input"
							type="text"
							:placeholder="__('Name of the menu')"
							autofocus
							@keydown.esc="naming = false" />
					</form>
				</nav>

				<section v-if="menu" class="nse-panel">
					<header class="nse-panel-head">
						<h2>{{ menu.title }}</h2>
						<span v-if="shownWhere" class="nse-badge">{{ __("Online") }}</span>
						<span class="nse-levels">{{ __("{0} levels at most", [menu.levels]) }}</span>
						<template v-if="!shownWhere">
							<button
								v-if="!sureMenu"
								type="button"
								class="nse-textbutton nse-remove"
								@click="sureMenu = true">
								{{ __("Remove this menu") }}
							</button>
							<span v-else class="nse-confirm nse-confirm-inline" role="group">
								<span class="nse-confirm-text">{{ __("Really remove this menu?") }}</span>
								<button type="button" class="nse-button nse-button-ink" @click="removeMenu">
									{{ __("Remove") }}
								</button>
								<button type="button" class="nse-button" @click="sureMenu = false">
									{{ __("Cancel") }}
								</button>
							</span>
						</template>
					</header>

					<ul class="nse-tree">
						<li
							v-for="row in rows"
							:key="row.entry.name"
							class="nse-row"
							:class="{
								'is-off': !row.entry.enabled || row.entry.hidden,
								[`is-${drop?.side}`]: drop?.over === row.entry.name,
							}"
							:style="{ paddingLeft: `${12 + (row.level - 1) * 34}px` }"
							draggable="true"
							@dragstart="dragged = row.entry.name"
							@dragover="over($event, row.entry.name)"
							@dragleave="drop = null"
							@drop.prevent="dropped"
							@dragend="drop = dragged = null">
							<span class="nse-grip"><Icon name="grip" /></span>
							<button
								v-if="row.entry.children.length"
								type="button"
								class="nse-iconbutton"
								:aria-expanded="!folded.has(row.entry.name)"
								:aria-label="__('Show the entries under {0}', [row.entry.title])"
								@click="fold(row.entry.name)">
								<Icon :name="folded.has(row.entry.name) ? 'right' : 'down'" />
							</button>
							<button type="button" class="nse-row-title" @click="edit(row.entry, row.parent)">
								{{ row.entry.title }}
							</button>
							<span v-if="row.entry.hidden" class="nse-badge" data-off>
								{{ __("Not shown on the site") }}
							</span>
							<span
								class="nse-pill"
								:class="{ 'is-broken': row.entry.link_type && !row.entry.url }"
								:title="target(row.entry)">
								<Icon :name="iconOf(row.entry.link_type)" />
								{{ target(row.entry) }}
							</span>
							<button
								type="button"
								class="nse-iconbutton"
								:aria-expanded="acting === row.entry.name"
								:aria-label="__('Actions for {0}', [row.entry.title])"
								@click="acting = acting === row.entry.name ? '' : row.entry.name">
								<Icon name="more" />
							</button>
							<div v-if="acting === row.entry.name" class="nse-actions" role="menu">
								<button type="button" role="menuitem" @click="edit(row.entry, row.parent)">
									{{ __("Edit") }}
								</button>
								<button
									v-if="row.level < menu.levels"
									type="button"
									role="menuitem"
									@click="add(row.entry.name)">
									{{ __("Add an entry under it") }}
								</button>
								<button v-if="row.index > 0" type="button" role="menuitem" @click="move(row, -1)">
									{{ __("Move up") }}
								</button>
								<button
									v-if="row.index < siblings(row) - 1"
									type="button"
									role="menuitem"
									@click="move(row, 1)">
									{{ __("Move down") }}
								</button>
							</div>
						</li>
					</ul>
					<button type="button" class="nse-add" @click="add(menu.name)">
						<Icon name="plus" />
						{{ __("Add an entry") }}
					</button>
				</section>

				<aside v-if="menu" class="nse-side">
					<SitePreview :entries="menu.entries" />
					<p class="nse-preview-head">{{ __("Direct link to this menu") }}</p>
					<LinkBox tab="menus" :element="menu.name" />
				</aside>
			</div>

			<EntryDrawer
				v-if="drawer && menu"
				:key="drawer.entry?.name || drawer.parent"
				:menu="menu.name"
				:menu-title="menu.title"
				:parent="drawer.parent"
				:entry="drawer.entry"
				:site="overview.site"
				:call="call"
				@close="closeDrawer"
				@saved="saved" />
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { Call } from "./api";
import EntryDrawer from "./EntryDrawer.vue";
import Icon from "./Icon.vue";
import { iconOf } from "./kinds";
import LinkBox from "./LinkBox.vue";
import { dropTarget, flatten, type Entry, type Row, type Side } from "./model";
import { pathFor } from "./paths";
import { chosenSite } from "./site";
import SitePreview from "./SitePreview.vue";
import { __ } from "./translate";

type Overview = {
	sites: { name: string; label: string }[];
	site: string;
	header_menu: string | null;
	footer_menu: string | null;
	menus: { name: string; title: string; shown: "header" | "footer" | null; place?: string }[];
};
type Menu = { name: string; title: string; levels: number; entries: Entry[] };

const props = defineProps<{
	element: string;
	call: Call;
	navigate: (path: string[], options?: { replace?: boolean }) => void;
}>();

const overview = ref<Overview>();
const menu = ref<Menu>();
const drawer = ref<{ entry: Entry | null; parent: string } | null>(null);
const folded = ref(new Set<string>());
const acting = ref("");
const naming = ref(false);
const newName = ref("");
const sureMenu = ref(false);
const problem = ref("");
const dragged = ref<string | null>(null);
const drop = ref<{ over: string; side: Side } | null>(null);

const rows = computed(() => (menu.value ? flatten(menu.value.entries, menu.value.name, folded.value) : []));
const shownWhere = computed(() => {
	const item = overview.value?.menus.find((found) => found.name === menu.value?.name);
	return item?.shown || item?.place;
});
// /site/menus/<menu>/<entry>
const wanted = computed(() => {
	const [name, entry] = props.element.split("/");
	return { name: name || "", entry: entry || "" };
});

// where the site's header and footer show it, then where another part of the site does (the shop)
const placeOf = (item: Overview["menus"][number]) => {
	const own =
		item.shown === "header"
			? __("Header of the site")
			: item.shown === "footer"
				? __("Bottom of every page")
				: "";
	return [own, item.place].filter(Boolean).join(" · ") || __("Not shown", [], "Site editor");
};
const target = (entry: Entry) => {
	if (!entry.link_type) return __("Heading");
	if (!entry.url) return __("{0} no longer online", [entry.kind_label]);
	const opens = `${entry.kind_label} · ${entry.link_label || entry.url}`;
	return entry.branch_label ? `${opens} · ${entry.branch_label}` : opens;
};

async function attempt(work: () => Promise<void>) {
	problem.value = "";
	try {
		await work();
	} catch (error) {
		problem.value = (error as Error).message;
	}
}

const ask = <T,>(method: string, args: Record<string, unknown> = {}) =>
	props.call<T>(`builder.site_editor.menus.${method}`, args);

// an answer that arrives after another site was asked for is dropped
let asked = 0;

async function load(site: string | null = chosenSite.value) {
	const mine = ++asked;
	await attempt(async () => {
		const found = await ask<Overview>("overview", { profile: site });
		if (mine !== asked) return;
		chosenSite.value = found.site;
		overview.value = found;
		await open();
	});
}

function choose(site: string) {
	chosenSite.value = site;
	// the menu of the site left behind is not to be edited while the other one is read
	menu.value = undefined;
	drawer.value = null;
	load(site);
}

/** Show the menu the address names, else the header's, and the entry it names. */
async function open() {
	const found = overview.value;
	const mine = asked;
	if (!found) return;
	const name =
		found.menus.find((item) => item.name === wanted.value.name)?.name ??
		found.header_menu ??
		found.menus[0]?.name;
	sureMenu.value = false;
	const read = name ? await ask<Menu>("read", { menu: name }) : undefined;
	if (mine !== asked) return;
	menu.value = read;
	const row = rows.value.find((item) => item.entry.name === wanted.value.entry);
	drawer.value = row ? { entry: row.entry, parent: row.parent } : null;
}

function edit(entry: Entry, parent: string) {
	acting.value = "";
	drawer.value = { entry, parent };
}

function add(parent: string) {
	acting.value = "";
	drawer.value = { entry: null, parent };
}

function closeDrawer() {
	drawer.value = null;
	if (wanted.value.entry) props.navigate(pathFor("menus", wanted.value.name), { replace: true });
}

async function saved() {
	closeDrawer();
	await attempt(async () => {
		menu.value = await ask<Menu>("read", { menu: menu.value?.name });
	});
}

function fold(name: string) {
	const next = new Set(folded.value);
	next.has(name) ? next.delete(name) : next.add(name);
	folded.value = next;
}

const siblings = (row: Row) => rows.value.filter((item) => item.parent === row.parent).length;

async function place(name: string, parent: string, index: number) {
	await attempt(async () => {
		await ask("move_entry", { menu: menu.value?.name, name, parent, index });
	});
	await attempt(async () => {
		menu.value = await ask<Menu>("read", { menu: menu.value?.name });
	});
}

function move(row: Row, by: number) {
	acting.value = "";
	place(row.entry.name, row.parent, row.index + by);
}

// the top quarter of a row drops before it, the bottom quarter after it, the middle under it
function over(event: DragEvent, name: string) {
	const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
	const ratio = (event.clientY - box.top) / box.height;
	const side: Side = ratio < 0.25 ? "before" : ratio > 0.75 ? "after" : "inside";
	const possible =
		dragged.value && dropTarget(rows.value, dragged.value, name, side, menu.value?.levels ?? 3);
	drop.value = possible ? { over: name, side } : null;
	if (possible) event.preventDefault();
}

function dropped() {
	const at = drop.value;
	const name = dragged.value;
	drop.value = dragged.value = null;
	if (!at || !name) return;
	const found = dropTarget(rows.value, name, at.over, at.side, menu.value?.levels ?? 3);
	if (found) place(name, found.parent, found.index);
}

async function create() {
	if (!newName.value.trim()) return;
	await attempt(async () => {
		const name = await ask<string>("create_menu", {
			title: newName.value,
			profile: overview.value?.site || null,
		});
		naming.value = false;
		newName.value = "";
		await load();
		props.navigate(pathFor("menus", name));
	});
}

async function removeMenu() {
	await attempt(async () => {
		await ask("delete_menu", { menu: menu.value?.name });
		props.navigate(pathFor("menus"), { replace: true });
		await load();
	});
}

watch(
	() => props.element,
	() => attempt(open),
);
onMounted(() => load());
</script>
