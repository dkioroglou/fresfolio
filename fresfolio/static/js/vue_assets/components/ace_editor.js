const { defineComponent } = Vue;

const VIM_STORAGE_KEY = 'fresfolio-ace-vim-mode';
let vimSetupDone = false;
const registeredSnippetScopes = new Set();

function readVimPreference() {
    const stored = localStorage.getItem(VIM_STORAGE_KEY);
    return stored === null ? true : stored === 'true';
}

// Vim mappings and ex commands are global (shared by all Ace instances on the page),
// so they are defined only once and dispatched to the editor that runs them via cm.ace.
function setupVimOnce(Vim) {
    if (vimSetupDone) return;
    vimSetupDone = true;
    const run = (cm, action, ...args) => cm.ace?.fresfolioActions?.[action]?.(...args);
    // Map 'jk' to behave exactly like '<Esc>' during insert mode
    Vim.map("jk", "<Esc>", "insert");
    Vim.defineEx("write", "w", (cm) => run(cm, 'save'));
    Vim.defineEx("quit", "q", (cm) => run(cm, 'quit'));
    Vim.defineEx("q!", "q!", (cm) => run(cm, 'quit'));
    Vim.defineEx("wq", "wq", (cm) => run(cm, 'saveAndQuit'));
    Vim.defineEx("snippet", "snip", (cm, params) => run(cm, 'snippet', params.args && params.args[0]));
}

const AceEditor = defineComponent({
    name: 'AceEditor',
    props: {
        content: { type: String, default: '' },
        mode: { type: String, default: 'markdown' },
        theme: { type: String, default: 'github_dark' },
        fontSize: { type: String, default: '14px' },
        snippets: { type: Object, default: null }
    },
    emits: ['save', 'quit', 'save-and-quit', 'ready'],
    data() {
        return {
            vimEnabled: readVimPreference()
        };
    },
    created() {
        // Kept outside data() on purpose: the Ace instance must not be made reactive.
        this.editor = null;
    },
    mounted() {
        this.initEditor();
    },
    beforeUnmount() {
        this.destroyEditor();
    },
    watch: {
        vimEnabled(enabled) {
            localStorage.setItem(VIM_STORAGE_KEY, enabled ? 'true' : 'false');
            this.applyKeyboardHandler();
            this.$nextTick(() => this.editor?.focus());
        }
    },
    methods: {
        initEditor() {
            const editor = ace.edit(this.$refs.editorEl);
            this.editor = editor;

            editor.setTheme("ace/theme/" + this.theme);
            editor.session.setMode("ace/mode/" + this.mode);
            editor.setOptions({
                fontSize: this.fontSize,
                showPrintMargin: false,   // remove vertical line that marks 80 characters width
                wrap: true,
                scrollPastEnd: 0.2        // allow scrolling a bit past the last line
            });
            editor.session.setUseWrapMode(true);
            editor.renderer.setScrollMargin(0, 10);   // 10px padding at the bottom

            editor.setValue(this.content || '', -1);  // -1 moves cursor to the start

            // Actions used by the global Vim ex commands
            editor.fresfolioActions = {
                save: () => this.$emit('save'),
                quit: () => this.$emit('quit'),
                saveAndQuit: () => this.$emit('save-and-quit'),
                snippet: (name) => this.insertSnippet(name)
            };

            // Saving also works without Vim
            editor.commands.addCommand({
                name: "fresfolioSave",
                bindKey: { win: "Ctrl-S", mac: "Command-S" },
                exec: () => this.$emit('save')
            });

            this.applyKeyboardHandler();

            editor.gotoLine(1, 0, true);
            editor.clearSelection();
            editor.focus();
            editor.resize();

            this.setupSnippets();
            this.$emit('ready');
        },
        applyKeyboardHandler() {
            if (!this.editor) return;
            if (!this.vimEnabled) {
                this.editor.setKeyboardHandler(null); // back to the default Ace keybindings
                return;
            }
            ace.config.loadModule("ace/keyboard/vim", (vimModule) => {
                // Editor may have been closed or Vim switched off while the module was loading
                if (!this.editor || !this.vimEnabled) return;
                setupVimOnce(vimModule.CodeMirror.Vim);
                this.editor.setKeyboardHandler(vimModule.handler);
            });
        },
        setupSnippets() {
            if (!this.snippets) return;
            ace.config.loadModule("ace/ext/language_tools", () => {
                if (!this.editor) return;
                this.editor.setOptions({
                    enableSnippets: true,
                    enableBasicAutocompletion: true,
                    enableLiveAutocompletion: false,
                });

                this.editor.commands.addCommand({
                    name: "triggerAutocomplete",
                    bindKey: { win: "Ctrl-l", mac: "Ctrl-l" },
                    exec: (editor) => editor.execCommand("startAutocomplete"),
                });

                // Snippets are registered once per mode (scope)
                if (!registeredSnippetScopes.has(this.mode)) {
                    registeredSnippetScopes.add(this.mode);
                    const snippetManager = ace.require("ace/snippets").snippetManager;
                    snippetManager.register(
                        Object.entries(this.snippets).map(([name, content]) => ({
                            name,
                            tabTrigger: name,
                            content,
                        })),
                        this.mode
                    );
                }

                this.editor.commands.on("afterExec", (e) => {
                    if (e.command.name === "expandSnippet") this.centerCursor();
                });
            });
        },
        insertSnippet(name) {
            const content = this.snippets && this.snippets[name];
            const snippetsModule = ace.require("ace/snippets");
            if (!content || !this.editor || !snippetsModule) return;
            snippetsModule.snippetManager.insertSnippet(this.editor, content);
            this.centerCursor();
        },
        centerCursor() {
            setTimeout(() => this.editor?.renderer.scrollCursorIntoView(null, 0.5), 0);
        },
        destroyEditor() {
            if (this.editor) {
                this.editor.fresfolioActions = null;
                this.editor.destroy();
                this.editor = null;
            }
        },
        // Public API (used through template refs)
        getValue() {
            return this.editor ? this.editor.getValue() : null;
        },
        setValue(value) {
            this.editor?.setValue(value ?? '', -1);
        },
        resize() {
            this.editor?.resize();
        },
        focus() {
            this.editor?.focus();
        }
    },
    template: `
<div class="fresfolio-ace-editor" style="display: flex; flex-direction: column; min-height: 0;">
    <div class="row items-center justify-end no-wrap q-px-sm" style="min-height: 30px;">
        <slot name="toolbar"></slot>
        <div>
            <q-toggle
                v-model="vimEnabled"
                dense
                left-label
                size="sm"
                color="primary"
                label="Vim"
                :dark="$q.dark.isActive"
            />
            <q-tooltip :delay="500">
                Toggle Vim keybindings. Ctrl/Cmd+S saves in both modes.
            </q-tooltip>
        </div>
    </div>
    <div ref="editorEl" style="flex: 1; width: 100%; min-height: 0;"></div>
</div>
    `
});

export default AceEditor;
