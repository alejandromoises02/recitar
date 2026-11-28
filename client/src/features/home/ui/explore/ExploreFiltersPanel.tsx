import type { LayoutChangeEvent } from "react-native";
import { View } from "react-native";
import { BoundExploreFilters } from "./BoundExploreFilters";
import { EXPLORE_ANCHOR } from "../skip-link/skip-link.constants";
import { styles } from "./ExploreFiltersPanel.styles";

/** The explore filters as a list row; once it scrolls away the compact filter bar takes its place. */
export function ExploreFiltersPanel({ onLayout }: { onLayout?: (event: LayoutChangeEvent) => void }) {
  return (
    <View style={styles.backing} onLayout={onLayout} nativeID={EXPLORE_ANCHOR} tabIndex={-1}>
      <View style={styles.underlay}>
        <BoundExploreFilters />
      </View>
    </View>
  );
}
