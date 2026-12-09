import { Component, proxy, signal, types, useProps } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";
import { useAutofocus, useService } from "@web/core/utils/hooks";

export class DraftDialog extends Component {
    static template = "oski_ai_lab.DraftDialog";
    static components = { Dialog };

    instructionRef = signal.ref();

    setup() {
        this.props = useProps({
            close: types.function(),
            resModel: types.string(),
            resId: types.number(),
            onInsert: types.function(),
        });
        this.orm = useService("orm");
        useAutofocus({ ref: this.instructionRef });
        this.state = proxy({ instruction: "", text: "", busy: false });
    }

    async onClickPropose() {
        if (!this.state.instruction.trim() || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const result = await this.orm.call("ailab.writer", "draft_message", [
                this.props.resModel,
                this.props.resId,
                this.state.instruction,
            ]);
            this.state.text = result.text;
        } finally {
            this.state.busy = false;
        }
    }

    onClickInsert() {
        this.props.onInsert(this.state.text);
        this.props.close();
    }
}
