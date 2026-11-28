import { useCallback, useMemo, useState } from "react";
import type { LayoutChangeEvent } from "react-native";
import { Platform, Text, View } from "react-native";
import { useWindowSize } from "../../../design/hydration";
import Animated, { Easing, FadeIn, FadeOut, LinearTransition } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { fluid } from "../../../design/fluid";
import { motion, spacing, typography } from "../../../design/tokens";
import { cardRows, exploreRows } from "../application/explore";
import { homeLayout } from "../application/home-layout";
import { BrandLogo } from "./BrandLogo";
import { CompactFilterBar } from "./explore/CompactFilterBar";
import { ExploreProvider } from "./explore/explore-context";
import { BLOCK_GAP, BLOCK_MIN_WIDTH, CARD_GAP, CARD_MIN_WIDTH, ROW_SHIFT_MS } from "./explore/explore.constants";
import { ExploreFooter } from "./explore/ExploreFooter";
import type { ListRow } from "./explore/ExploreRowView";
import { ExploreRowView } from "./explore/ExploreRowView";
import { FiltersSheet } from "./explore/FiltersSheet";
import { useCompactBar } from "./explore/use-compact-bar";
import { useExplore } from "./explore/use-explore";
import { PageTint } from "./page-tint/PageTint";
import { PageTintProvider } from "./page-tint/page-tint-context";
import { HomeSection } from "./HomeSection";
import { LangSwitch } from "./LangSwitch";
import { SkipLink } from "./skip-link/SkipLink";
import { END_REACHED_THRESHOLD, PHONE_WIDTH } from "./HomeScreen.constants";
import { headlineSizing, styles } from "./HomeScreen.styles";
import { useStrings } from "./strings";
import { heading } from "./a11y";

/**
 * The home is one virtualised list: the sections are its header, then the explore filters and the
 * explore listing (group titles, day blocks or cards) are its rows, so only the visible rows are drawn.
 */
export function HomeScreen() {
  const strings = useStrings();
  const { width } = useWindowSize();
  const insets = useSafeAreaInsets();
  const layout = homeLayout(width);
  const gutter = width < PHONE_WIDTH ? spacing.md : spacing.xl;
  // iOS insets the content under the status bar by itself; Android draws edge to edge.
  const paddingTop = Platform.OS === "android" ? insets.top + spacing.md : spacing.md;

  const explore = useExplore();
  // Wide screens get cards side by side; phones get compact day blocks.
  const cards = layout.kind === "split";
  const listWidth = width - 2 * gutter;
  const [minWidth, gap] = cards ? [CARD_MIN_WIDTH, CARD_GAP] : [BLOCK_MIN_WIDTH, BLOCK_GAP];
  const columns = Math.max(1, Math.floor((listWidth + gap) / (minWidth + gap)));
  const itemWidth = (listWidth - (columns - 1) * gap) / columns;
  const rows = useMemo<ListRow[]>(
    () => [FILTERS_ROW, ...(cards ? cardRows : exploreRows)(explore.groups, columns, explore.collapsed)],
    [cards, explore.groups, columns, explore.collapsed],
  );

  // The whole panel is never pinned (it would cover much of the screen): once it scrolls away a compact bar takes its place.
  const compactBar = useCompactBar(insets.top, paddingTop);
  const [sheetOpen, setSheetOpen] = useState(false);
  const openSheet = useCallback(() => setSheetOpen(true), []);
  const closeSheet = useCallback(() => setSheetOpen(false), []);

  const { onPanelLayout } = compactBar;
  const [barHeight, setBarHeight] = useState(0);
  const onBarLayout = useCallback((event: LayoutChangeEvent) => setBarHeight(event.nativeEvent.layout.height), []);
  const stickyTop = barHeight;
  const renderItem = useCallback(
    ({ item }: { item: ListRow }) => (
      <ExploreRowView
        row={item}
        apiBase={explore.apiBase}
        itemWidth={itemWidth}
        fadeIn={item.kind !== "filters" && item.kind !== "group" && item.group === explore.opened}
        updating={explore.updating}
        onPanelLayout={item.kind === "filters" ? onPanelLayout : undefined}
        stickyTop={stickyTop}
      />
    ),
    [explore.apiBase, itemWidth, explore.opened, explore.updating, onPanelLayout, stickyTop],
  );

  const header = (
    <View style={styles.header} onLayout={compactBar.onHeaderLayout}>
      <SkipLink />
      <View style={styles.topRow}>
        <BrandLogo size={fluid(typography.logo.size, width)} />
        <LangSwitch />
      </View>
      <Text {...heading(1)} style={[styles.headline, headlineSizing(fluid(typography.display.size, width))]}>
        {strings.headlineLead}
        <Text style={styles.city}>{strings.headlineCity}</Text>
      </Text>
      {layout.kind === "stacked" ? (
        layout.order.map((section) => <HomeSection key={section} section={section} />)
      ) : (
        <>
          <View style={styles.hero}>
            <View style={{ flex: layout.leftShare }}>
              <HomeSection section={layout.left} />
            </View>
            <View style={{ flex: 1 - layout.leftShare }}>
              <HomeSection section={layout.right} />
            </View>
          </View>
          {layout.below.map((section) => (
            <HomeSection key={section} section={section} />
          ))}
        </>
      )}
    </View>
  );

  return (
    <PageTintProvider>
      <ExploreProvider value={explore}>
        <View style={styles.root} role="main">
          <PageTint />
          <Animated.FlatList
            style={styles.screen}
            contentInsetAdjustmentBehavior="automatic"
            contentContainerStyle={[styles.content, { paddingHorizontal: gutter, paddingTop }]}
            data={rows}
            keyExtractor={keyOf}
            renderItem={renderItem}
            ItemSeparatorComponent={cards ? CardRowGap : RowGap}
            ListHeaderComponent={header}
            ListFooterComponent={<ExploreFooter />}
            onEndReached={explore.fetchMore}
            onEndReachedThreshold={END_REACHED_THRESHOLD}
            keyboardShouldPersistTaps="handled"
            itemLayoutAnimation={ROW_SHIFT}
            onScroll={compactBar.onScroll}
          />
          {compactBar.visible ? (
            <Animated.View
              entering={FadeIn.duration(motion.duration.fast)}
              exiting={FadeOut.duration(motion.duration.quick)}
              style={[styles.compactBar, { paddingTop: insets.top, paddingHorizontal: gutter }]}
              onLayout={onBarLayout}
            >
              <CompactFilterBar onOpenFilters={openSheet} withVenues={cards} />
            </Animated.View>
          ) : null}
        </View>
        <FiltersSheet visible={sheetOpen} onClose={closeSheet} />
      </ExploreProvider>
    </PageTintProvider>
  );
}

const keyOf = (row: ListRow) => row.key;
const ROW_SHIFT = LinearTransition.duration(ROW_SHIFT_MS).easing(Easing.bezier(...motion.easing.smoothOut));
const FILTERS_ROW: ListRow = { kind: "filters", key: "filters" };
const RowGap = () => <View style={styles.rowGap} />;
const CardRowGap = () => <View style={styles.cardRowGap} />;
