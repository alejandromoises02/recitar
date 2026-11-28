import { Pressable, Text, View } from "react-native";
import { useStrings } from "../strings";
import { styles } from "./CompactFilterBar.styles";
import { useExploreContext } from "./explore-context";
import { SearchField } from "./SearchField";
import { VenueChips } from "./VenueChips";

type Props = { onOpenFilters: () => void; withVenues: boolean };

/** Once the filter panel scrolls away, this bar stays on top with the search and a way back to every
 * filter; wide screens (`withVenues`) also keep the venue chips under it. */
export function CompactFilterBar({ onOpenFilters, withVenues }: Props) {
  const explore = useExploreContext();
  const { explore: strings } = useStrings();
  const bar = (
    <View style={styles.bar}>
      <View style={styles.search}>
        <SearchField value={explore.filters.text} onChange={(value) => explore.set("text", value)} />
      </View>
      <Pressable
        onPress={onOpenFilters}
        accessibilityRole="button"
        accessibilityLabel={strings.filtersButtonLabel(explore.activeCount)}
        style={({ pressed }) => [styles.button, explore.activeCount > 0 && styles.buttonActive, pressed && styles.pressed]}
      >
        <Text style={[styles.buttonText, explore.activeCount > 0 && styles.buttonTextActive]}>
          {strings.filtersButton(explore.activeCount)}
        </Text>
      </Pressable>
    </View>
  );
  if (!withVenues) return bar;
  return (
    <View style={styles.wide}>
      {bar}
      <VenueChips venues={explore.venues} selected={explore.filters.venues} onVenue={explore.toggleVenue} onAllVenues={() => explore.set("venues", [])} />
    </View>
  );
}
