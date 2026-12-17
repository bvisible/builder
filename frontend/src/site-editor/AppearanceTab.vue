<!-- //// Neoffice — added file (no upstream equivalent): the Appearance screen. The brand of a site (logo, colours, fonts,
//// corners, social addresses), with a preview of it: the pages and the shop read these same settings. -->
<template>
	<div class="nse-appearance">
		<p v-if="problem" class="nse-problem" role="alert">{{ problem }}</p>
		<p v-if="!look" class="nse-wait">{{ __("Loading…") }}</p>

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

			<div class="nse-columns">
				<section class="nse-panel nse-look">
					<h2 class="nse-look-title">{{ __("Logo") }}</h2>
					<div class="nse-logo-box">
						<img v-if="logoShown" :src="logoShown" :alt="look.site_name" />
						<strong v-else>{{ look.logo.text || look.site_name }}</strong>
						<label class="nse-button">
							<Icon name="upload" />
							{{ __("Replace") }}
							<input
								type="file"
								class="nse-file"
								accept="image/png,image/jpeg,image/webp,image/gif"
								@change="replaceLogo" />
						</label>
					</div>

					<template v-for="group in colourGroups" :key="group.title">
						<h2 class="nse-look-title">{{ group.title }}</h2>
						<div class="nse-swatches">
							<label v-for="colour in group.colours" :key="colour.field" class="nse-swatch">
								<input
									type="color"
									:value="hex6(values[colour.field])"
									@input="values[colour.field] = ($event.target as HTMLInputElement).value" />
								<span>
									<strong>{{ colour.label }}</strong>
									<small>{{ values[colour.field] }}</small>
								</span>
							</label>
						</div>
					</template>

					<h2 class="nse-look-title">{{ __("Fonts") }}</h2>
					<label v-for="font in fontFields" :key="font.field" class="nse-field">
						<span class="nse-label">{{ font.label }}</span>
						<select v-model="values[font.field]" class="nse-input">
							<option v-for="choice in look.choices[font.field]" :key="choice" :value="choice">
								{{ choice }}
							</option>
						</select>
					</label>
					<label class="nse-field">
						<span class="nse-label">{{ __("Corners") }}</span>
						<select v-model="values.radius_style" class="nse-input">
							<option v-for="choice in look.choices.radius_style" :key="choice" :value="choice">
								{{ __(choice) }}
							</option>
						</select>
					</label>

					<h2 class="nse-look-title">{{ __("Social networks") }}</h2>
					<label v-for="network in NETWORKS" :key="network.field" class="nse-field">
						<span class="nse-label">{{ network.label }}</span>
						<input v-model="values[network.field]" class="nse-input" type="url" placeholder="https://" />
					</label>
				</section>

				<div class="nse-look-preview">
					<p class="nse-preview-head">{{ __("Preview: pages and shop read the same settings") }}</p>
					<div class="nse-window" :style="paint">
						<div class="nse-window-bar">
							<span />
							<span />
							<span />
						</div>
						<div class="nse-look-header">
							<img v-if="logoShown" :src="logoShown" alt="" />
							<strong v-else>{{ look.logo.text || look.site_name }}</strong>
							<span v-for="name in menuNames" :key="name">{{ name }}</span>
						</div>
						<div class="nse-look-hero">
							<h3>{{ __("A title of your site") }}</h3>
							<p>{{ __("A paragraph of text, as your visitors will read it.") }}</p>
							<span class="nse-look-button">{{ __("A button") }}</span>
							<span class="nse-look-link">{{ __("A link") }}</span>
						</div>
						<div class="nse-look-footer">
							<strong>{{ look.site_name }}</strong>
							<div v-for="column in columns" :key="column.name">
								<b>{{ column.title }}</b>
								<span v-for="link in column.links" :key="link">{{ link }}</span>
							</div>
						</div>
					</div>
					<LinkBox tab="appearance" element="" />
				</div>
			</div>
		</template>
	</div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import type { Call, Upload } from "./api";
import Icon from "./Icon.vue";
import LinkBox from "./LinkBox.vue";
import { footerColumns, type Entry } from "./model";
import { chosenSite } from "./site";
import { __ } from "./translate";

type Look = Record<string, string> & {
	choices: Record<string, string[]>;
	logo: { url: string; text: string };
	font_stylesheets: string[];
	site_name: string;
};

const RADII: Record<string, string> = { Sharp: "0px", Subtle: "4px", Rounded: "12px", Soft: "20px" };
const NETWORKS = [
	{ field: "facebook_url", label: "Facebook" },
	{ field: "instagram_url", label: "Instagram" },
	{ field: "linkedin_url", label: "LinkedIn" },
	{ field: "youtube_url", label: "YouTube" },
	{ field: "twitter_url", label: "X" },
	{ field: "pinterest_url", label: "Pinterest" },
];
const colourGroups = [
	{
		title: __("Colours"),
		colours: [
			{ field: "primary_color", label: __("Primary") },
			{ field: "secondary_color", label: __("Secondary") },
			{ field: "background_color", label: __("Background") },
			{ field: "text_color", label: __("Text") },
		],
	},
	{
		title: __("Header and footer"),
		colours: [
			{ field: "header_bg_color", label: __("Header background") },
			{ field: "header_text_color", label: __("Header text") },
			{ field: "footer_bg_color", label: __("Footer background") },
			{ field: "footer_text_color", label: __("Footer text") },
		],
	},
];
const fontFields = [
	{ field: "heading_font", label: __("Titles") },
	{ field: "body_font", label: __("Text") },
];
const FIELDS = [
	...colourGroups.flatMap((group) => group.colours.map((colour) => colour.field)),
	...fontFields.map((font) => font.field),
	"radius_style",
	...NETWORKS.map((network) => network.field),
];

const props = defineProps<{ call: Call; upload: Upload }>();

const look = ref<Look>();
const values = reactive<Record<string, string>>({});
const menuNames = ref<string[]>([]);
const columns = ref<{ name: string; title: string; links: string[] }[]>([]);
const sites = ref<{ name: string; label: string }[]>([]);
const site = computed(() => chosenSite.value ?? "");
const busy = ref(false);
const problem = ref("");

// the picture uploaded and not saved yet
const newLogo = ref("");
const logoShown = computed(() => newLogo.value || look.value?.logo.url || "");
const changed = computed(
	() => !!look.value && (!!newLogo.value || FIELDS.some((field) => values[field] !== look.value?.[field])),
);
const paint = computed(() => ({
	"--look-primary": values.primary_color,
	"--look-secondary": values.secondary_color,
	"--look-background": values.background_color,
	"--look-text": values.text_color,
	"--look-header-bg": values.header_bg_color,
	"--look-header-text": values.header_text_color,
	"--look-footer-bg": values.footer_bg_color,
	"--look-footer-text": values.footer_text_color,
	"--look-heading": `"${values.heading_font}", serif`,
	"--look-body": `"${values.body_font}", sans-serif`,
	"--look-radius": RADII[values.radius_style] ?? "4px",
}));

/** The browser's colour field takes #rrggbb only. */
function hex6(value: string) {
	const short = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/i.exec(value || "");
	if (short) return `#${short[1]}${short[1]}${short[2]}${short[2]}${short[3]}${short[3]}`;
	return /^#[0-9a-f]{6}/i.test(value || "") ? value.slice(0, 7) : "#000000";
}

// a font is declared in the document, never inside the editor's shadow root
function addStylesheets(urls: string[]) {
	for (const url of urls) {
		if (document.querySelector(`link[href="${url}"]`)) continue;
		const link = document.createElement("link");
		link.rel = "stylesheet";
		link.href = url;
		document.head.appendChild(link);
	}
}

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

// an answer that arrives after another site was asked for is dropped
let asked = 0;

async function load() {
	const mine = ++asked;
	await attempt(async () => {
		const overview = await props.call<{
			site: string;
			sites: { name: string; label: string }[];
			header_menu: string | null;
			footer_menu: string | null;
		}>("builder.site_editor.menus.overview", { profile: chosenSite.value });
		const found = await props.call<Look>("builder.site_editor.appearance.read", {
			profile: overview.site || null,
		});
		if (mine !== asked) return;
		chosenSite.value = overview.site;
		sites.value = overview.sites;
		look.value = found;
		newLogo.value = "";
		for (const field of FIELDS) values[field] = found[field];
		addStylesheets(found.font_stylesheets);
		const read = async (menu: string | null) =>
			menu
				? (await props.call<{ entries: Entry[] }>("builder.site_editor.menus.read", { menu })).entries
				: [];
		const shown = (entries: Entry[]) => entries.filter((entry) => entry.enabled);
		menuNames.value = shown(await read(overview.header_menu))
			.slice(0, 4)
			.map((entry) => entry.title);
		columns.value = footerColumns(await read(overview.footer_menu), __("Links"))
			.slice(0, 3)
			.map((column) => ({
				name: column.name,
				title: column.title,
				links: column.links.map((link) => link.title),
			}));
	});
}

function choose(name: string) {
	chosenSite.value = name;
	look.value = undefined;
	load();
}

async function save() {
	await attempt(async () => {
		const wanted = Object.fromEntries(FIELDS.map((field) => [field, values[field]]));
		const profile = site.value || null;
		await props.call("builder.site_editor.appearance.save", { values: wanted, profile });
		look.value = { ...(look.value as Look), ...wanted } as Look;
		if (!newLogo.value) return;
		const logo = await props.call<Look["logo"]>("builder.site_editor.appearance.set_logo", {
			file_url: newLogo.value,
			profile,
		});
		look.value = { ...(look.value as Look), logo } as Look;
		newLogo.value = "";
	});
}

async function replaceLogo(event: Event) {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	input.value = "";
	if (!file) return;
	await attempt(async () => {
		newLogo.value = await props.upload(file);
	});
}

watch(
	() => [values.heading_font, values.body_font],
	async ([heading_font, body_font]) => {
		if (!look.value || (heading_font === look.value.heading_font && body_font === look.value.body_font))
			return;
		try {
			addStylesheets(
				await props.call<string[]>("builder.site_editor.appearance.fonts", { heading_font, body_font }),
			);
		} catch {
			// the preview falls back on the font stack; saving still says what is wrong
		}
	},
);

onMounted(load);
</script>
