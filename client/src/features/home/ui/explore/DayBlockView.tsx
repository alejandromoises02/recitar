import { memo } from "react";
import { Platform, Text, View } from "react-native";
import type { DayBlock } from "../../application/explore";
import { AgendaRow } from "./AgendaRow";
import { styles } from "./DayBlockView.styles";
import { useLang } from "../../../../i18n/lang-context";
import { spokenDate } from "../../application/show-labels";
import { maxFontScale, spacing } from "../../../../design/tokens";

/** `stickyTop`: on web the date stays this far from the top of the list while its day scrolls by. */
type Props = { block: DayBlock; apiBase: string; width: number; stickyTop: number };

/** One day: its date once on the left, its shows as compact rows on the right. */
export const DayBlockView = memo(function DayBlockView({ block, apiBase, width, stickyTop }: Props) {
  const lang = useLang();
  return (
    <View style={[styles.block, { width }]}>
      <View style={styles.dateColumn}>
        <View
          style={[styles.date, Platform.OS === "web" && [styles.dateSticky, { top: stickyTop + spacing.xs }]]}
          accessible
          role="heading"
          aria-level={4}
          aria-label={`${spokenDate(block.iso, new Date(), lang)}${block.note ? `, ${block.note}` : ""}`}
        >
          <Text style={styles.small} maxFontSizeMultiplier={maxFontScale.dateColumn}>
            {block.weekday}
          </Text>
          <Text style={styles.day} maxFontSizeMultiplier={maxFontScale.dateColumn}>
            {block.day}
          </Text>
          <Text style={styles.small} maxFontSizeMultiplier={maxFontScale.dateColumn}>
            {block.month}
          </Text>
          {block.note ? (
            <Text style={styles.note} maxFontSizeMultiplier={maxFontScale.dateColumn}>
              {block.note}
            </Text>
          ) : null}
        </View>
      </View>
      <View style={styles.rows} role="list">
        {block.items.map(({ key, show, date, timeKnown }, index) => (
          <AgendaRow key={key} show={show} date={date} timeKnown={timeKnown} apiBase={apiBase} divided={index > 0} />
        ))}
      </View>
    </View>
  );
});
