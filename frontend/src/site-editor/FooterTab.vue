<!-- //// Neoffice — added file (no upstream equivalent): the Footer screen. The footer as the site reads it, its columns
//// (the footer menu: a heading per column, its links under it) and its few words and switches. -->
<template>
	<div class="nse-footer">
		<p v-if="problem" ref="problemBox" class="nse-problem" role="alert">{{ problem }}</p>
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
				<!-- the blocks under the columns, as the site draws them: each one only when it has something to say -->
				<div v-if="contactLines.length" class="nse-footer-column">
					<p>{{ __("Contact") }}</p>
					<span v-for="line in contactLines" :key="line">{{ line }}</span>
				</div>
				<div v-if="hoursLines.length" class="nse-footer-column">
					<p>{{ __("Opening hours") }}</p>
					<span v-for="line in hoursLines" :key="line">{{ line }}</span>
				</div>
				<div v-if="values.footer_payment_image || values.vat_number" class="nse-footer-facts">
					<img v-if="values.footer_payment_image" :src="values.footer_payment_image" :alt="__('Payment methods')" />
					<span v-if="values.vat_number">{{ __("VAT number: {0}", [values.vat_number]) }}</span>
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

			<h2 class="nse-blocks-title">{{ __("Under the columns") }}</h2>
			<p class="nse-note">
				{{ __("What a shop's footer shows besides its links. Each block appears on the site when it has something to say.") }}
			</p>
			<div ref="blocksBox" class="nse-blocks">
				<section id="nse-block-contact" class="nse-panel nse-block" :class="{ 'is-here': here === 'contact' }">
					<header class="nse-panel-head">
						<h2>{{ __("Contact") }}</h2>
						<label class="nse-switch nse-block-switch">
							<span>{{ __("Show") }}</span>
							<input v-model="contact" type="checkbox" role="switch" :aria-label="__('Show the contact')" />
						</label>
					</header>
					<div class="nse-footer-fields">
						<label class="nse-field">
							<span class="nse-label">{{ __("Phone") }}</span>
							<input v-model="values.business_phone" class="nse-input" type="tel" />
						</label>
						<label class="nse-field">
							<span class="nse-label">{{ __("E-mail") }}</span>
							<input v-model="values.business_email" class="nse-input" type="email" />
						</label>
						<label class="nse-field">
							<span class="nse-label">{{ __("Address") }}</span>
							<input v-model="values.business_address" class="nse-input" type="text" />
						</label>
						<p class="nse-note">{{ __("These are also the details your site gives about your business.") }}</p>
						<LinkBox tab="footer" element="contact" />
					</div>
				</section>

				<section id="nse-block-hours" class="nse-panel nse-block" :class="{ 'is-here': here === 'hours' }">
					<header class="nse-panel-head">
						<h2>{{ __("Opening hours") }}</h2>
					</header>
					<div class="nse-footer-fields">
						<label class="nse-field">
							<span class="nse-label">{{ __("In your own words") }}</span>
							<textarea
								v-model="values.footer_hours_text"
								class="nse-input nse-textarea"
								rows="4"
								:placeholder="__('Mon–Fri: 8:00–17:00')"></textarea>
							<span class="nse-note">{{ __("One line per day or range; shown as you write it.") }}</span>
						</label>
						<label class="nse-switch">
							<span>{{ __("Weekly hours of your shop") }}</span>
							<input v-model="hours" type="checkbox" role="switch" />
						</label>
						<LinkBox tab="footer" element="hours" />
					</div>
				</section>

				<section id="nse-block-payment" class="nse-panel nse-block" :class="{ 'is-here': here === 'payment' }">
					<header class="nse-panel-head">
						<h2>{{ __("Payment methods") }}</h2>
					</header>
					<div class="nse-footer-fields">
						<div class="nse-logo-box">
							<img
								v-if="values.footer_payment_image"
								:src="values.footer_payment_image"
								:alt="__('Payment methods')" />
							<span v-else class="nse-note">{{ __("No picture yet.") }}</span>
							<span class="nse-logo-actions">
								<label class="nse-button">
									<Icon name="upload" />
									{{ values.footer_payment_image ? __("Replace") : __("Upload a picture") }}
									<input
										type="file"
										class="nse-file"
										accept="image/png,image/jpeg,image/webp,image/gif"
										@change="replacePayments" />
								</label>
								<button v-if="values.footer_payment_image" type="button" class="nse-button" @click="values.footer_payment_image = ''">
									{{ __("Remove") }}
								</button>
							</span>
						</div>
						<p class="nse-note">{{ __("A picture of the logos of the cards and wallets you accept.") }}</p>
						<LinkBox tab="footer" element="payment" />
					</div>
				</section>

				<section id="nse-block-vat" class="nse-panel nse-block" :class="{ 'is-here': here === 'vat' }">
					<header class="nse-panel-head">
						<h2>{{ __("VAT number") }}</h2>
					</header>
					<div class="nse-footer-fields">
						<label class="nse-field">
							<span class="nse-label">{{ __("VAT number") }}</span>
							<input v-model="values.vat_number" class="nse-input" type="text" placeholder="CHE-123.456.789 TVA" />
						</label>
						<LinkBox tab="footer" element="vat" />
					</div>
				</section>

				<section id="nse-block-social" class="nse-panel nse-block" :class="{ 'is-here': here === 'social' }">
					<header class="nse-panel-head">
						<h2>{{ __("Social networks") }}</h2>
						<label class="nse-switch nse-block-switch">
							<span>{{ __("Show") }}</span>
							<input v-model="social" type="checkbox" role="switch" :aria-label="__('Show the social networks')" />
						</label>
					</header>
					<div class="nse-footer-fields">
						<p class="nse-note">
							{{ __("Facebook, Instagram, LinkedIn, YouTube, X and Pinterest: their addresses are set in Appearance.") }}
						</p>
						<button type="button" class="nse-button" @click="navigate(['appearance'])">
							{{ __("Open Appearance") }}
						</button>
						<LinkBox tab="footer" element="social" />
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
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import type { Call, Upload } from "./api";
import EntryDrawer from "./EntryDrawer.vue";
import Icon from "./Icon.vue";
import LinkBox from "./LinkBox.vue";
import { footerBlock, footerColumns, type Entry } from "./model";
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
	show_footer_contact: number;
	business_phone: string;
	business_email: string;
	business_address: string;
	footer_hours_text: string;
	footer_payment_image: string;
	vat_number: string;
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
	"show_footer_contact",
	"business_phone",
	"business_email",
	"business_address",
	"footer_hours_text",
	"footer_payment_image",
	"vat_number",
] as const;

const props = defineProps<{
	/** the block the address names (/site-editor/footer/<block>), or nothing */
	element: string;
	call: Call;
	upload: Upload;
	navigate: (path: string[]) => void;
}>();

const footer = ref<Footer>();
const values = reactive({
	footer_description: "",
	copyright_text: "",
	footer_template: "",
	footer_menu_source: "",
	show_social_links: 0,
	show_opening_hours: 0,
	show_footer_contact: 0,
	business_phone: "",
	business_email: "",
	business_address: "",
	footer_hours_text: "",
	footer_payment_image: "",
	vat_number: "",
});
const entries = ref<Entry[]>([]);
const sites = ref<{ name: string; label: string }[]>([]);
const site = computed(() => chosenSite.value ?? "");
const drawer = ref<{ entry: Entry | null; parent: string } | null>(null);
const dragged = ref<string | null>(null);
const busy = ref(false);
const problem = ref("");
const problemBox = ref<HTMLElement>();
const blocksBox = ref<HTMLElement>();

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
const contact = computed({
	get: () => !!values.show_footer_contact,
	set: (on) => (values.show_footer_contact = on ? 1 : 0),
});
// what the site draws: the contact only when it is switched on and has a line, the hours line by line
const contactLines = computed(() =>
	values.show_footer_contact
		? [values.business_phone, values.business_email, values.business_address]
				.map((line) => line.trim())
				.filter(Boolean)
		: [],
);
const hoursLines = computed(() =>
	values.footer_hours_text
		.split("\n")
		.map((line) => line.trim())
		.filter(Boolean),
);
const here = computed(() => footerBlock(props.element));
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
		// the fields are far under the sentence now that the screen has cards: bring it into view
		await nextTick();
		problemBox.value?.scrollIntoView({ block: "center" });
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
		await showBlock();
	});
}

/** Bring the block the address names into view, with the cursor in its first field. */
async function showBlock() {
	if (!here.value) return;
	await nextTick();
	// the editor lives in a shadow root: `document` cannot see inside it, so look under the cards' own box
	const block = blocksBox.value?.querySelector<HTMLElement>(`#nse-block-${here.value}`);
	if (!block) return;
	// at once, not smoothly: a smooth scroll inside the dashboard's own scroller stops half way and leaves the card cut
	const place = () => block.scrollIntoView({ block: "center" });
	place();
	block.querySelector<HTMLElement>("input:not([type=file]), textarea, button")?.focus({ preventScroll: true });
	keepInPlace(place);
}

/** What a person does with the screen: once they do it, the card is theirs to scroll. */
const PERSON = ["wheel", "touchstart", "pointerdown", "keydown"];
let letGo: (() => void) | undefined;

/**
 * The page goes on growing for a moment after it is drawn (fonts, the dashboard's own panels), and the card an address
 * names, in the last row, slid out of view. Keep it where the address put it for two seconds, or until the person
 * scrolls or types.
 */
function keepInPlace(place: () => void) {
	letGo?.();
	const frame = blocksBox.value?.closest(".nse-frame");
	const root = blocksBox.value?.getRootNode();
	if (!frame || !root) return;
	const observer = new ResizeObserver(place);
	observer.observe(frame);
	const stop = () => {
		observer.disconnect();
		window.clearTimeout(timer);
		for (const name of PERSON) root.removeEventListener(name, stop);
		letGo = undefined;
	};
	const timer = window.setTimeout(stop, 2000);
	for (const name of PERSON) root.addEventListener(name, stop, { passive: true });
	letGo = stop;
}

async function replacePayments(event: Event) {
	const input = event.target as HTMLInputElement;
	const file = input.files?.[0];
	input.value = "";
	if (!file) return;
	await attempt(async () => {
		values.footer_payment_image = await props.upload(file);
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

watch(here, () => footer.value && showBlock());
onMounted(load);
onBeforeUnmount(() => letGo?.());
</script>
