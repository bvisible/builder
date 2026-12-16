<!-- //// Neoffice — added file (no upstream equivalent): the Information pages screen, the list of the site's
//// information and legal pages. One of them opens in PageEditor. -->
<template>
	<PageEditor v-if="element" :name="element" :call="call" :navigate="navigate" />
	<div v-else class="nse-pages">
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
				<div class="nse-split">
					<button type="button" class="nse-button nse-button-ink" @click="starting = INFORMATION">
						<Icon name="plus" />
						{{ __("Create a page") }}
					</button>
					<button
						type="button"
						class="nse-button nse-button-ink"
						:aria-label="__('Choose the kind of page')"
						:aria-expanded="menu"
						@click="menu = !menu">
						<Icon name="down" />
					</button>
					<div v-if="menu" class="nse-actions" role="menu">
						<button
							v-for="kind in [INFORMATION, ...overview.legal_types]"
							:key="kind"
							type="button"
							role="menuitem"
							@click="start(kind)">
							{{ labelOf(kind) }}
						</button>
					</div>
				</div>
			</div>

			<div v-if="overview.terms_missing" class="nse-warning">
				<p>
					<strong>{{ __("Your sales terms are not published.") }}</strong>
					{{ __("A shop shows them at the bottom of every page.") }}
				</p>
				<button type="button" class="nse-button" @click="completeTerms">{{ __("Complete them") }}</button>
			</div>

			<form v-if="starting" class="nse-panel nse-new" @submit.prevent="create">
				<label class="nse-field">
					<span class="nse-label">{{ __("Title") }} · {{ labelOf(starting) }}</span>
					<input
						v-model="title"
						class="nse-input"
						type="text"
						maxlength="140"
						autofocus
						@keydown.esc="starting = ''" />
				</label>
				<button type="submit" class="nse-button nse-button-ink" :disabled="!title.trim() || busy">
					{{ __("Create") }}
				</button>
				<button type="button" class="nse-textbutton" @click="starting = ''">{{ __("Cancel") }}</button>
			</form>

			<div class="nse-filters" role="group" :aria-label="__('Which pages')">
				<button
					v-for="choice in filters"
					:key="choice.name"
					type="button"
					class="nse-filter"
					:aria-pressed="choice.name === filter"
					@click="filter = choice.name">
					{{ choice.label }}
				</button>
			</div>

			<p v-if="!overview.pages.length" class="nse-note">{{ __("No information page yet.") }}</p>
			<table v-else class="nse-table">
				<thead>
					<tr>
						<th>{{ __("Page") }}</th>
						<th>{{ __("Type") }}</th>
						<th>{{ __("Address") }}</th>
						<th>{{ __("Where it appears") }}</th>
						<th>{{ __("Status") }}</th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="page in listed" :key="page.name">
						<td>
							<button
								type="button"
								class="nse-textbutton nse-open"
								@click="navigate(pathFor('pages', page.name))">
								{{ page.title }}
							</button>
						</td>
						<td>{{ labelOf(page.legal_type || INFORMATION) }}</td>
						<td class="nse-muted">/{{ page.route }}</td>
						<td class="nse-muted">{{ placesOf(page.shown_in) }}</td>
						<td>
							<span class="nse-badge" :data-off="!page.published || undefined">
								{{ page.published ? __("Published", [], "Page status") : __("Draft") }}
							</span>
						</td>
					</tr>
				</tbody>
			</table>
			<p class="nse-note">{{ __("The other pages of your site are drawn in the Builder.") }}</p>
			<LinkBox tab="pages" element="" />
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { Call } from "./api";
import Icon from "./Icon.vue";
import LinkBox from "./LinkBox.vue";
import PageEditor from "./PageEditor.vue";
import { pathFor } from "./paths";
import { chosenSite, resolveSite } from "./site";
import { __ } from "./translate";

type Row = {
	name: string;
	title: string;
	route: string;
	legal_type: string;
	published: number;
	shown_in: string[];
};
type Overview = {
	sites: { name: string; label: string }[];
	site: string;
	pages: Row[];
	legal_types: string[];
	terms_missing: boolean;
};

const INFORMATION = "Information";
const TERMS = "Terms of sale";

const props = defineProps<{ element: string; call: Call; navigate: (path: string[]) => void }>();

const overview = ref<Overview>();
const filter = ref("all");
const menu = ref(false);
const starting = ref("");
const title = ref("");
const busy = ref(false);
const problem = ref("");

const labels: Record<string, string> = {
	[INFORMATION]: __("Information"),
	"Legal notice": __("Legal notice"),
	"Privacy policy": __("Privacy policy"),
	[TERMS]: __("Terms of sale"),
	"Returns and refunds": __("Returns and refunds"),
	Delivery: __("Delivery"),
};
const labelOf = (kind: string) => labels[kind] ?? kind;
const placesOf = (places: string[]) =>
	places.map((place) => (place === "checkout" ? __("Online checkout") : __("Footer"))).join(", ");

const filters = computed(() => [
	{ name: "all", label: __("All ({0})", [overview.value?.pages.length ?? 0], "Site editor") },
	{ name: "published", label: __("Published", [], "Pages filter") },
	{ name: "drafts", label: __("Drafts") },
]);
const listed = computed(() =>
	(overview.value?.pages ?? []).filter(
		(page) => filter.value === "all" || (filter.value === "published") === !!page.published,
	),
);

// an answer that arrives after another site was asked for is dropped
let asked = 0;

async function load() {
	const mine = ++asked;
	problem.value = "";
	try {
		const found = await props.call<Overview>("builder.site_editor.pages.overview", {
			profile: (await resolveSite(props.call)) || null,
		});
		if (mine === asked) overview.value = found;
	} catch (error) {
		problem.value = (error as Error).message;
	}
}

function choose(site: string) {
	chosenSite.value = site;
	overview.value = undefined;
	load();
}

function start(kind: string) {
	menu.value = false;
	starting.value = kind;
	title.value = kind === INFORMATION ? "" : labelOf(kind);
}

function completeTerms() {
	const draft = overview.value?.pages.find((page) => page.legal_type === TERMS);
	if (draft) props.navigate(pathFor("pages", draft.name));
	else start(TERMS);
}

async function create() {
	busy.value = true;
	problem.value = "";
	try {
		const legal = starting.value !== INFORMATION;
		const name = await props.call<string>("builder.site_editor.pages.create", {
			nature: legal ? "Legal" : INFORMATION,
			legal_type: legal ? starting.value : "",
			title: title.value,
			profile: overview.value?.site || null,
		});
		starting.value = "";
		title.value = "";
		props.navigate(pathFor("pages", name));
	} catch (error) {
		problem.value = (error as Error).message;
	} finally {
		busy.value = false;
	}
}

onMounted(() => load());
// back from a page: its title or its state may have changed
watch(
	() => props.element,
	(element) => {
		if (!element) load();
	},
);
</script>
