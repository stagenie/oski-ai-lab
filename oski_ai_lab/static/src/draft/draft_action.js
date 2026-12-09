import { registerComposerAction } from "@mail/core/common/composer_actions";

import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

import { DraftDialog } from "./draft_dialog";

registerComposerAction("ailab-draft", {
    // Le fil d'un document, pas une conversation de Discussion, et pas la modification d'un message existant.
    condition: ({ composer }) =>
        Boolean(composer.targetThread) &&
        composer.targetThread.model !== "discuss.channel" &&
        composer.targetThread.id > 0 &&
        !composer.message,
    disabledCondition: ({ owner }) => owner.areAllActionsDisabled,
    icon: "wand_stars",
    name: _t("Rédiger avec l'IA"),
    onSelected: ({ composer, owner }) => {
        owner.ailabDialog.add(DraftDialog, {
            resModel: composer.targetThread.model,
            resId: composer.targetThread.id,
            onInsert: (text) => {
                composer.composerText = text;
                composer.autofocus++;
            },
        });
    },
    setup: ({ owner }) => {
        owner.ailabDialog = useService("dialog");
    },
    sequence: 10,
});
