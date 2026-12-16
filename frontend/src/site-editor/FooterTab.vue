<!-- //// Neoffice — added file (no upstream equivalent): the Footer screen. The footer as the site reads it, its columns
//// (the footer menu: a heading per column, its links under it) and its few words and switches. -->
<template>
	<div class="nse-footer">
		<p v-if="problem" class="nse-problem" role="alert">{{ problem }}</p>
		<p v-if="!footer" class="nse-wait">{{ __("Loading…") }}</p>

		<template v-else>
			<div class="nse-toolbar">
				<select
					v-if="sites.length > 1"
					class="nse-input nse-site"
					:aria-label="__('Site')"
					:value="site"
					@change="choose(($event.target as HTMLSelectElement).value)">
					<option v-for="item in sites" :key="item.name" :value="item.name">{{ item.label }}</option>
				</select>
				<a class="nse-button" href="/" target="_blank" rel="noopener">
					{{ __("See the site") }}
					<Icon name="external" />
				</a>
				<button type="button" class="nse-button nse-button-ink" :disabled="!changed || busy" @click="save">
					<Icon v-if="!changed" name="check" />
					{{ changed ? __("Save") : __("Saved") }}
				</button>
			</div>

			<div class="nse-footer-preview">
				<div class="nse-footer-brand">
					<strong>{{ footer.site_name }}</strong>
					<p>{{ values.footer_description }}</p>
				</div>
				<div v-for="column in shownColumns" :key="column.name" class="nse-footer-column">
					<p>{{ column.title }}</p>
					<span v-for="link in column.links" :key="link.name">{{ link.title }}</span>
				</div>
				<p class="nse-footer-bottom">
					{{ copyrightShown }}
					<template v-for="page in footer.legal" :key="page.url">· {{ page.label }}</template>
				</p>
			</div>

			<div class="nse-columns">
				<section class="nse-panel nse-footer-columns">
					<header class="nse-panel-head">
						<h2>{{ __("Columns") }}</h2>
						<span class="nse-levels">
							{{ __("The menu of the footer: the same editor as the other menus.") }}
						</span>
					</header>
					<div class="nse-column-cards">
						<div
							v-for="column in entries"
							:key="column.name"
							class="nse-column-card"
							@dragover.prevent
							@drop.prevent="dropInto(column)">
							<div
								class="nse-row"
								draggable="true"
								@dragstart.stop="dragged = column.name"
								@drop.prevent.stop="dropBefore(column, menu)">
								<span class="nse-grip"><Icon name="grip" /></span>
								<button type="button" class="nse-row-title" @click="edit(column, menu)">
									<strong>{{ column.title }}</strong>
								</button>
								<!-- a first-level entry may open something itself: its address says it is a link -->
								<span v-if="column.link_type" class="nse-levels">{{ column.url }}</span>
								<Icon v-if="column.link_type && !column.url" name="link" class="nse-broken" />
							</div>
							<div
								v-for="link in column.children"
								:key="link.name"
								class="nse-row"
								:class="{ 'is-off': !link.enabled }"
								draggable="true"
								@dragstart.stop="dragged = link.name"
								@dragover.prevent
								@drop.prevent.stop="dropBefore(link, column.name)">
								<span class="nse-grip"><Icon name="grip" /></span>
								<button type="button" class="nse-row-title" @click="edit(link, column.name)">
									{{ link.title }}
								</button>
								<Icon v-if="link.link_type && !link.url" name="link" class="nse-broken" />
							</div>
							<button type="button" class="nse-add" @click="add(column.name)">
								<Icon name="plus" />
								{{ __("Link") }}
							</button>
						</div>
					</div>
					<button type="button" class="nse-add" @click="add(menu)">
						<Icon name="plus" />
						{{ __("Add a column") }}
					</button>
				</section>

				<section class="nse-panel nse-side nse-footer-content">
					<header class="nse-panel-head">
						<h2>{{ __("Content") }}</h2>
					</header>
					<div class="nse-footer-fields">
						<label class="nse-field">
							<span class="nse-label">{{ __("Layout") }}</span>
							<select v-model="values.footer_template" class="nse-input">
								<option v-for="choice in footer.choices.footer_template" :key="choice" :value="choice">
									{{ __(choice) }}
								</option>
							</select>
						</label>
						<label class="nse-field">
							<span class="nse-label">{{ __("Links of the footer") }}</span>
							<select v-model="values.footer_menu_source" class="nse-input">
								<option v-for="choice in footer.choices.footer_menu_source" :key="choice" :value="choice">
									{{ __(choice) }}
								</option>
							</select>
						</label>
						<label class="nse-field">
							<span class="nse-label">{{ __("Sentence under the logo") }}</span>
							<input v-model="values.footer_description" class="nse-input" type="text" />
						</label>
						<label class="nse-field">
							<span class="nse-label">{{ __("Copyright line") }}</span>
							<input v-model="values.copyright_text" class="nse-input" type="text" />
						</label>
						<label class="nse-switch">
							<span>{{ __("Opening hours") }}</span>
							<input v-model="hours" type="checkbox" role="switch" />
						</label>
						<label class="nse-switch">
							<span>{{ __("Social networks") }}</span>
							<input v-model="social" type="checkbox" role="switch" />
						</label>
						<div class="nse-field">
							<span class="nse-label">{{ __("Legal links, added by themselves") }}</span>
							<p class="nse-legal">
								<span v-for="page in footer.legal" :key="page.url" class="nse-badge">{{ page.label }}</span>
								<span v-if="!footer.legal.length">{{ __("No legal page is published yet.") }}</span>
							</p>
						</div>
					</div>
				</section>
			</div>

			<EntryDrawer
				v-if="drawer"
				:key="drawer.entry?.name || drawer.parent"
				:menu="menu"
				:menu-title="__('Footer')"
				:parent="drawer.parent"
				:entry="drawer.entry"
				:site="site"
				:call="call"
				@close="drawer = null"
				@saved="saved" />
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import type { Call } from "./api";
import EntryDrawer from "./EntryDrawer.vue";
import Icon from "./Icon.vue";
import { footerColumns, type Entry } from "./model";
import { chosenSite } from "./site";
import { __ } from "./translate";

type Footer = {
	menu: string;
	footer_description: string;
	copyright_text: string;
	footer_template: string;
	footer_menu_source: string;
	show_social_links: number;
	show_opening_hours: number;
	choices: Record<string, string[]>;
	site_name: string;
	legal: { label: string; url: string }[];
};

const FIELDS = [
	"footer_description",
	"copyright_text",
	"footer_template",
	"footer_menu_source",
	"show_social_links",
	"show_opening_hours",
] as const;

const props = defineProps<{ call: Call }>();

const footer = ref<Footer>();
const values = reactive({
	footer_description: "",
	copyright_text: "",
	footer_template: "",
	footer_menu_source: "",
	show_social_links: 0,
	show_opening_hours: 0,
});
const entries = ref<Entry[]>([]);
const sites = ref<{ name: string; label: string }[]>([]);
const site = computed(() => chosenSite.value ?? "");
const drawer = ref<{ entry: Entry | null; parent: string } | null>(null);
const dragged = ref<string | null>(null);
const busy = ref(false);
const problem = ref("");

const menu = computed(() => footer.value?.menu ?? "");
const changed = computed(
	() => !!footer.value && FIELDS.some((field) => values[field] !== footer.value?.[field]),
);
const social = computed({
	get: () => !!values.show_social_links,
	set: (on) => (values.show_social_links = on ? 1 : 0),
});
const hours = computed({
	get: () => !!values.show_opening_hours,
	set: (on) => (values.show_opening_hours = on ? 1 : 0),
});
const shownColumns = computed(() => footerColumns(entries.value, __("Links")));
const copyrightShown = computed(() =>
	values.copyright_text
		.replace("{year}", String(new Date().getFullYear()))
		.replace("{site_name}", footer.value?.site_name ?? ""),
);

async function attempt(work: () => Promise<void>) {
	problem.value = "";
	busy.value = true;
	try {
		await work();
	} catch (error) {
		problem.value = (error as Error).message;
	} finally {
		busy.value = false;
	}
}

async function readColumns() {
	const found = await props.call<{ entries: Entry[] }>("builder.site_editor.menus.read", {
		menu: menu.value,
	});
	entries.value = found.entries;
}

async function load() {
	await attempt(async () => {
		const wanted = chosenSite.value;
		const overview = await props.call<{ site: string; sites: { name: string; label: string }[] }>(
			"builder.site_editor.menus.overview",
			{ profile: wanted },
		);
		const read = await props.call<Footer>("builder.site_editor.footer.read", {
			profile: overview.site || null,
		});
		// another site was chosen while this one was being read
		if (chosenSite.value !== wanted) return;
		chosenSite.value = overview.site;
		sites.value = overview.sites;
		footer.value = read;
		for (const field of FIELDS) (values as Record<string, unknown>)[field] = read[field];
		await readColumns();
	});
}

function choose(name: string) {
	chosenSite.value = name;
	footer.value = undefined;
	entries.value = [];
	drawer.value = null;
	load();
}

async function save() {
	await attempt(async () => {
		await props.call("builder.site_editor.footer.save", {
			values: { ...values },
			profile: site.value || null,
		});
		footer.value = { ...(footer.value as Footer), ...values };
	});
}

const edit = (entry: Entry, parent: string) => (drawer.value = { entry, parent });
const add = (parent: string) => (drawer.value = { entry: null, parent });

async function saved() {
	drawer.value = null;
	await attempt(readColumns);
}

async function move(name: string, parent: string, index: number) {
	await attempt(async () => {
		await props.call("builder.site_editor.menus.move_entry", { menu: menu.value, name, parent, index });
	});
	await attempt(readColumns);
}

/** The siblings of the drop, without the entry being moved. */
const around = (parent: string) =>
	(parent === menu.value
		? entries.value
		: (entries.value.find((column) => column.name === parent)?.children ?? [])
	)
		.map((entry) => entry.name)
		.filter((name) => name !== dragged.value);

function dropBefore(entry: Entry, parent: string) {
	const name = dragged.value;
	// a column stays a column: it never goes among the links
	const isColumn = entries.value.some((item) => item.name === name);
	const index = around(parent).indexOf(entry.name);
	dragged.value = null;
	if (!name || name === entry.name || (isColumn && parent !== menu.value)) return;
	move(name, parent, Math.max(0, index));
}

function dropInto(column: Entry) {
	const name = dragged.value;
	dragged.value = null;
	if (!name || entries.value.some((item) => item.name === name)) return;
	move(name, column.name, column.children.filter((link) => link.name !== name).length);
}

onMounted(load);
</script>
