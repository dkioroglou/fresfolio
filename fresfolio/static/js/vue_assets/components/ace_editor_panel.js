const { defineComponent } = Vue;

import AceEditor from '/static/js/vue_assets/components/ace_editor.js';

const ACE_MODE_MAPPER = {
    "MD": "markdown",
    "TXT": "markdown",
    "PY": "python",
    "HTML": "html",
    "JS": "javascript",
    "SH": "sh",
    "R": "r",
    "Rscript": "r",
    "CSV": "csv",
    "TSV": "tsv",
    "JSON": "json",
    "TEX": "latex"
};

const AceEditorPanel = defineComponent({
    name: 'AceEditorPanel',
    components: {
        AceEditor
    },
    data() {
        return {
            show: false,
            isMinimized: false,
            isExpanded: false,
            filePath: "",
            fileTitle: "",
            mode: "markdown",
            initialContent: "",
            editorKey: 0,
            isSaving: false
        };
    },
    methods: {
        open(fileJSON) {
            if (this.show) {
                this.$q.dialog({
                    title: 'Close previously open file?',
                    message: 'Any unsaved changes will be lost.',
                    cancel: true,
                }).onOk(() => {
                    this.close();
                    this.load(fileJSON);
                });
            } else {
                this.load(fileJSON);
            }
        },
        getRelativeFilePathFromUrl(fileUrl) {
            const url = new URL(fileUrl, window.location.origin);
            // Removes the leading "/api/files/"
            return url.pathname.replace(/^\/api\/files\//, "");
        },
        async load(fileJSON) {
            try {
                const response = await fetch(fileJSON['url'], { method: "GET" });
                if (response.ok) {
                    const data = await response.json();
                    const relativePath = this.getRelativeFilePathFromUrl(fileJSON['url']);
                    this.filePath = relativePath;
                    this.fileTitle = relativePath.slice(relativePath.indexOf('/') + 1);
                    this.initialContent = data['fileContents'];
                    this.mode = ACE_MODE_MAPPER[fileJSON['extension']] || "markdown";
                    this.isMinimized = false;
                    this.editorKey++;   // always mount a fresh Ace instance
                    this.show = true;
                } else {
                    const responseText = await response.text();
                    this.$q.notify({
                        message: responseText,
                        color: 'negative',
                        position: "top-right"
                    });
                }
            } catch (error) {
                console.error(error);
            }
        },
        close() {
            this.show = false;
        },
        onAfterEnter() {
            this.$refs.editor?.resize();
            this.$refs.editor?.focus();
        },
        toggleMinimize() {
            this.isMinimized = !this.isMinimized;
            // Ace needs a resize hint when revealed again
            if (!this.isMinimized) {
                this.$nextTick(() => this.$refs.editor?.resize());
            }
        },
        toggleExpand() {
            this.isExpanded = !this.isExpanded;
            this.$nextTick(() => this.$refs.editor?.resize());
        },
        async save() {
            // Read content synchronously so ':wq' still saves after the panel closes
            const content = this.$refs.editor?.getValue();
            if (content == null) return;
            const filePath = this.filePath;
            this.isSaving = true;
            try {
                const response = await fetch("/api/store-ace-editor-content", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                    },
                    body: JSON.stringify({
                        "file_path": filePath,
                        "file_content": content
                    })
                });

                if (response.ok) {
                    this.$q.notify({
                        message: "File saved.",
                        color: 'green',
                        position: "top-right"
                    });
                } else {
                    const responseText = await response.text();
                    this.$q.notify({
                        message: responseText,
                        color: 'negative',
                        position: "top-right"
                    });
                }
            } catch (error) {
                console.error(error);
            } finally {
                this.isSaving = false;
            }
        },
        saveAndQuit() {
            this.save();
            this.close();
        }
    },
    template: `
<Teleport to="body">
    <Transition name="panel-slide" @after-enter="onAfterEnter">
        <div
            v-if="show"
            class="bottom-panel app-bg-color-5"
            :class="{ minimized: isMinimized }"
            :style="{ height: isMinimized ? 'auto' : isExpanded ? '90vh' : '400px' }"
        >
            <!-- Header / Toolbar -->
            <div class="bottom-panel__header" @dblclick="toggleMinimize">
                <span class="bottom-panel__title">Editor: {{fileTitle}}</span>
                <div class="bottom-panel__actions">
                    <q-btn
                        flat dense round
                        :icon="isExpanded ? 'fullscreen_exit' : 'fullscreen'"
                        @click="toggleExpand"
                        size="sm"
                    />
                    <q-btn
                        flat dense round
                        :icon="isMinimized ? 'expand_less' : 'expand_more'"
                        @click="toggleMinimize"
                        size="sm"
                    />
                    <q-btn
                        flat dense round
                        icon="close"
                        @click="close"
                        size="sm"
                    />
                </div>
            </div>

            <!-- Collapsible body -->
            <Transition name="panel-body">
                <div
                    v-show="!isMinimized"
                    class="bottom-panel__body"
                    :style="{ height: isExpanded ? 'calc(90vh - 40px)' : 'calc(400px - 40px)' }"
                    style="display: flex; flex-direction: column;"
                >
                    <ace-editor
                        ref="editor"
                        :key="editorKey"
                        :content="initialContent"
                        :mode="mode"
                        theme="github_dark"
                        style="flex: 1; width: 100%;"
                        @save="save"
                        @save-and-quit="saveAndQuit"
                        @quit="close"
                    />
                    <div class="bottom-panel__footer">
                        <q-btn color="primary" label="Save" :loading="isSaving" @click="save" />
                    </div>
                </div>
            </Transition>
        </div>
    </Transition>
</Teleport>
    `
});

export default AceEditorPanel;
