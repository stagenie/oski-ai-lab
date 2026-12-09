import { Component, proxy, t, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class FillWidget extends Component {
    static template = "oski_ai_lab.FillWidget";

    props = useProps({
        ...standardWidgetProps,
        field: t.string(),
    });

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({ busy: false });
    }

    async onClick() {
        const record = this.props.record;
        // La proposition se calcule au serveur, sur la fiche enregistrée : on enregistre d'abord.
        if (!(await record.save())) {
            return;
        }
        this.state.busy = true;
        try {
            const { value } = await this.orm.call("ailab.field.rule", "propose", [
                record.resModel,
                record.resId,
                this.props.field,
            ]);
            if (value) {
                // update() modifie la fiche à l'écran ; c'est l'utilisateur qui enregistre, ou qui annule.
                await record.update({ [this.props.field]: value });
            } else {
                this.notification.add(_t("L'IA n'a rien proposé pour ce champ."), { type: "warning" });
            }
        } finally {
            this.state.busy = false;
        }
    }
}

export const fillWidget = {
    component: FillWidget,
    extractProps: ({ attrs }) => ({ field: attrs.field }),
    additionalClasses: ["d-inline-block"],
};

registry.category("view_widgets").add("ailab_fill", fillWidget);
