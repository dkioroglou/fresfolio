const { defineComponent } = Vue;

import AceEditor from '/static/js/vue_assets/components/ace_editor.js';

// Must match InstructionsUtils.NAME_REGEX and MAX_DESCRIPTION_LENGTH in utils/classes.py
const INSTRUCTIONS_NAME_REGEX = /^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/;
const MAX_DESCRIPTION_LENGTH = 300;

const ChatSettings = defineComponent({
    name: 'ChatSettings',
    components: {
        AceEditor
    },
    props: {
        modelValue: { type: Boolean, default: false }
    },
    emits: ['update:modelValue', 'insert-instruction'],
    data() {
        return {
            instructions: [],
            loading: false,
            view: 'list',            // 'list' or 'editor'
            editorMode: 'create',    // 'create' or 'edit'
            originalName: '',
            form: { name: '', description: '', isDefault: false },
            editorContent: '',
            saved: { name: '', description: '', content: '' },
            editorKey: 0,
            isSaving: false,
            busyName: null,
            maxDescriptionLength: MAX_DESCRIPTION_LENGTH
        };
    },
    computed: {
        dialogTitle() {
            if (this.view === 'list') return 'AI instructions';
            return this.editorMode === 'create' ? 'New instructions' : 'Edit instructions: ' + this.originalName;
        }
    },
    watch: {
        modelValue(isOpen) {
            if (isOpen) {
                this.view = 'list';
                this.fetchInstructions();
            }
        }
    },
    methods: {
        notify(message, color = 'negative') {
            this.$q.notify({ message: message, color: color, position: "top-right" });
        },
        postJSON(url, body) {
            return fetch(url, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(body || {})
            });
        },
        normalizeDescription(text) {
            return (text || '').trim().replace(/\s+/g, ' ');
        },
        nameRule(val) {
            const name = (val || '').trim();
            if (!INSTRUCTIONS_NAME_REGEX.test(name)) {
                return "Use letters, digits, '_' or '-' (max 64 characters, no spaces).";
            }
            const key = name.toLowerCase();
            const original = this.editorMode === 'edit' ? this.originalName.toLowerCase() : null;
            if (key !== original && this.instructions.some(e => e.name.toLowerCase() === key)) {
                return "Instructions with this name already exist.";
            }
            return true;
        },
        descriptionRule(val) {
            const description = this.normalizeDescription(val);
            if (!description) return "A short description is required.";
            if (description.length > MAX_DESCRIPTION_LENGTH) return `Max ${MAX_DESCRIPTION_LENGTH} characters.`;
            return true;
        },
        defaultPosition(entry) {
            return this.instructions.filter(e => e.default === 'yes').findIndex(e => e.name === entry.name) + 1;
        },
        async fetchInstructions() {
            this.loading = true;
            try {
                const response = await this.postJSON("/api/get-ai-instructions", {});
                if (response.ok) {
                    const data = await response.json();
                    this.instructions = data['instructions'] || [];
                } else {
                    this.instructions = [];
                    this.notify(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notify("Cannot load AI instructions");
            } finally {
                this.loading = false;
            }
        },
        showEditor() {
            this.editorKey++;   // always mount a fresh Ace instance
            this.view = 'editor';
            this.$nextTick(() => {
                this.$refs.editor?.resize();
                this.$refs.editor?.focus();
            });
        },
        openCreate() {
            this.editorMode = 'create';
            this.originalName = '';
            this.form = { name: '', description: '', isDefault: false };
            this.editorContent = '';
            this.saved = { name: '', description: '', content: '' };
            this.showEditor();
        },
        async openEdit(entry) {
            this.busyName = entry.name;
            try {
                const response = await this.postJSON("/api/get-ai-instruction", { name: entry.name });
                if (!response.ok) {
                    this.notify(await response.text());
                    return;
                }
                const data = await response.json();
                const content = data['content'] ?? '';
                this.editorMode = 'edit';
                this.originalName = data['name'];
                this.form = { name: data['name'], description: data['description'], isDefault: data['default'] === 'yes' };
                this.editorContent = content;
                this.saved = { name: data['name'], description: data['description'], content: content };
                if (!data['file_exists']) {
                    this.notify(`File ${data['name']}.md is missing. Saving will recreate it.`, 'warning');
                }
                this.showEditor();
            } catch (error) {
                console.error(error);
                this.notify("Cannot load AI instructions");
            } finally {
                this.busyName = null;
            }
        },
        currentContent() {
            const value = this.$refs.editor?.getValue();
            return value == null ? this.saved.content : value;
        },
        isDirty() {
            if (this.view !== 'editor') return false;
            return this.form.name.trim() !== this.saved.name
                || this.normalizeDescription(this.form.description) !== this.saved.description
                || this.currentContent() !== this.saved.content;
        },
        confirmDiscard(onOk) {
            if (!this.isDirty()) {
                onOk();
                return;
            }
            this.$q.dialog({
                title: 'Discard unsaved changes?',
                message: 'Changes to these instructions have not been saved.',
                cancel: true
            }).onOk(onOk);
        },
        backToList() {
            this.confirmDiscard(() => {
                this.view = 'list';
            });
        },
        requestClose() {
            this.confirmDiscard(() => {
                this.view = 'list';
                this.$emit('update:modelValue', false);
            });
        },
        async saveInstruction(leaveEditor) {
            if (this.isSaving) return;
            const content = this.$refs.editor?.getValue();
            if (content == null) return;
            const name = this.form.name.trim();
            const description = this.normalizeDescription(this.form.description);

            const nameCheck = this.nameRule(name);
            if (nameCheck !== true) { this.notify(nameCheck); return; }
            const descriptionCheck = this.descriptionRule(description);
            if (descriptionCheck !== true) { this.notify(descriptionCheck); return; }
            if (!content.trim()) { this.notify("Instructions content is empty."); return; }

            const isCreate = this.editorMode === 'create';
            const url = isCreate ? "/api/create-ai-instruction" : "/api/update-ai-instruction";
            const body = isCreate
                ? { name: name, description: description, content: content, default: this.form.isDefault }
                : { oldName: this.originalName, name: name, description: description, content: content };

            this.isSaving = true;
            try {
                const response = await this.postJSON(url, body);
                if (response.ok) {
                    this.notify("Instructions saved.", 'green');
                    // After the first save, further saves of this editor update the same entry.
                    this.editorMode = 'edit';
                    this.originalName = name;
                    this.form.name = name;
                    this.form.description = description;
                    this.saved = { name: name, description: description, content: content };
                    await this.fetchInstructions();
                    if (leaveEditor) {
                        this.view = 'list';
                    }
                } else {
                    this.notify(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notify("Something went wrong");
            } finally {
                this.isSaving = false;
            }
        },
        async setDefault(entry, value) {
            this.busyName = entry.name;
            try {
                const response = await this.postJSON("/api/set-ai-instruction-default", { name: entry.name, default: value });
                if (response.ok) {
                    entry.default = value ? 'yes' : 'no';
                } else {
                    this.notify(await response.text());
                }
            } catch (error) {
                console.error(error);
                this.notify("Something went wrong");
            } finally {
                this.busyName = null;
            }
        },
        deleteInstruction(entry) {
            this.$q.dialog({
                title: `Delete instructions '${entry.name}'?`,
                message: `The file ${entry.name}.md will also be deleted.`,
                cancel: true,
                persistent: true
            }).onOk(async () => {
                this.busyName = entry.name;
                try {
                    const response = await this.postJSON("/api/delete-ai-instruction", { name: entry.name });
                    if (response.ok) {
                        const data = await response.json();
                        if (data['message']) {
                            this.notify(data['message'], 'warning');
                        } else {
                            this.notify("Instructions deleted.", 'green');
                        }
                        await this.fetchInstructions();
                    } else {
                        this.notify(await response.text());
                    }
                } catch (error) {
                    console.error(error);
                    this.notify("Something went wrong");
                } finally {
                    this.busyName = null;
                }
            });
        },
        insertInPrompt(entry) {
            this.$emit('insert-instruction', entry.name);
            this.$emit('update:modelValue', false);
        }
    },
    template: `
<q-dialog
    :model-value="modelValue"
    no-esc-dismiss
    no-backdrop-dismiss
>
    <q-card class="app-bg-color-5" style="width: 1200px; max-width: 90vw; max-height: 90vh; display: flex; flex-direction: column;">
        <q-card-section class="row items-center q-py-md bg-primary text-white">
            <q-icon name="tune" size="28px" class="q-mr-sm" />
            <div class="text-h6 ellipsis" style="max-width: 70%;">{{ dialogTitle }}</div>
            <q-space />
            <q-btn v-if="view === 'list'" flat dense no-caps icon="add" label="New" class="q-mr-sm" @click="openCreate" />
            <q-btn v-if="view === 'list'" flat round dense icon="refresh" class="q-mr-sm" @click="fetchInstructions">
                <q-tooltip>Reload instructions</q-tooltip>
            </q-btn>
            <q-btn icon="close" flat round dense @click="requestClose" />
        </q-card-section>

        <q-separator />

        <!-- LIST VIEW -->
        <q-card-section v-if="view === 'list'" class="q-pa-md" style="overflow: auto;">
            <div class="text-caption q-mb-md">
                Default instructions are sent as system instructions with every prompt, in the order listed.
                Other instructions are added to a prompt with a separate line per instructions:
                <code>@instructions: name</code>
            </div>

            <div v-if="loading" class="row justify-center q-my-lg">
                <q-spinner color="primary" size="2em" />
            </div>

            <div v-else-if="!instructions.length" class="app-main-text-color q-my-lg">
                No instructions found. Click "New" to create instructions.
            </div>

            <q-list v-else separator bordered class="rounded-borders">
                <q-item v-for="entry in instructions" :key="entry.name">
                    <q-item-section>
                        <q-item-label class="text-weight-medium">
                            {{ entry.name }}
                            <q-badge v-if="entry.default === 'yes'" color="primary" class="q-ml-sm">
                                default #{{ defaultPosition(entry) }}
                            </q-badge>
                            <q-badge v-if="!entry.file_exists" color="negative" class="q-ml-sm">
                                file missing
                            </q-badge>
                        </q-item-label>
                        <q-item-label caption>{{ entry.description }}</q-item-label>
                    </q-item-section>

                    <q-item-section side>
                        <div class="row items-center no-wrap q-gutter-sm">
                            <q-toggle
                                :model-value="entry.default === 'yes'"
                                @update:model-value="val => setDefault(entry, val)"
                                :disable="busyName === entry.name || (!entry.file_exists && entry.default !== 'yes')"
                                label="Default"
                                left-label
                                dense
                                color="primary"
                                :dark="$q.dark.isActive"
                            />
                            <q-btn
                                flat round dense
                                icon="input"
                                :disable="entry.default === 'yes' || !entry.file_exists"
                                @click="insertInPrompt(entry)"
                            >
                                <q-tooltip>Add "@instructions: {{ entry.name }}" to the prompt</q-tooltip>
                            </q-btn>
                            <q-btn
                                flat round dense
                                icon="edit"
                                :loading="busyName === entry.name"
                                @click="openEdit(entry)"
                            >
                                <q-tooltip>Edit</q-tooltip>
                            </q-btn>
                            <q-btn
                                flat round dense
                                icon="delete"
                                color="negative"
                                :disable="busyName === entry.name"
                                @click="deleteInstruction(entry)"
                            >
                                <q-tooltip>Delete</q-tooltip>
                            </q-btn>
                        </div>
                    </q-item-section>
                </q-item>
            </q-list>
        </q-card-section>

        <!-- EDITOR VIEW -->
        <q-card-section v-else class="q-pa-md">
            <div class="row q-col-gutter-md">
                <q-input
                    class="col-12 col-md-4"
                    v-model="form.name"
                    label="Name"
                    hint="Stored as [name].md"
                    dense
                    outlined
                    :dark="$q.dark.isActive"
                    :rules="[nameRule]"
                />
                <q-input
                    class="col-12 col-md-8"
                    v-model="form.description"
                    label="Short description"
                    dense
                    outlined
                    counter
                    :maxlength="maxDescriptionLength"
                    :dark="$q.dark.isActive"
                    :rules="[descriptionRule]"
                />
            </div>

            <q-toggle
                v-if="editorMode === 'create'"
                v-model="form.isDefault"
                class="q-mb-sm"
                label="Use as default instructions"
                dense
                color="primary"
                :dark="$q.dark.isActive"
            />

            <div style="height: 50vh; display: flex; flex-direction: column;">
                <ace-editor
                    ref="editor"
                    :key="editorKey"
                    :content="editorContent"
                    mode="markdown"
                    theme="github_dark"
                    style="flex: 1; width: 100%;"
                    @save="saveInstruction(false)"
                    @save-and-quit="saveInstruction(true)"
                    @quit="backToList"
                />
            </div>
        </q-card-section>

        <q-card-actions v-if="view === 'editor'" align="right" class="q-pa-md">
            <q-btn flat color="secondary" label="Back" @click="backToList" />
            <q-btn color="primary" label="Save" :loading="isSaving" @click="saveInstruction(true)" />
        </q-card-actions>
    </q-card>
</q-dialog>
    `
});

export default ChatSettings;

