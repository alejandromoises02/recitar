import { StyleSheet } from "react-native";
import { colors, fontFamily, spacing, typography } from "../../../design/tokens";
import { BLOCK_GAP, CARD_GAP } from "./explore/explore.constants";
import { HEADLINE_LINE_HEIGHT } from "./HomeScreen.constants";

export const headlineSizing = (size: number) => ({
  fontSize: size,
  lineHeight: size * HEADLINE_LINE_HEIGHT,
  letterSpacing: typography.display.letterSpacing * size,
});

export const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.background },
  screen: { flex: 1 },
  content: { paddingBottom: spacing.xxxl },
  header: { gap: spacing.lg },
  topRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: spacing.md },
  rowGap: { height: BLOCK_GAP },
  cardRowGap: { height: CARD_GAP },
  headline: { fontFamily: typography.display.fontFamily, color: colors.text, maxWidth: 900 },
  city: { fontFamily: fontFamily.logo, color: colors.accent },
  // Full width and up to the top edge, so nothing in the list shows beside it or behind the status bar.
  compactBar: {
    position: "absolute",
    top: 0,
    left: 0,
    right: 0,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.line,
    backgroundColor: colors.background,
  },
  hero: { flexDirection: "row", gap: spacing.xl, alignItems: "stretch" },
});
