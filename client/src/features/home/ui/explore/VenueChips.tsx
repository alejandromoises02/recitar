import { useState } from "react";
import type { Venue } from "../../../events/domain/venue";
import { venueChips } from "../../application/venue-filter";
import { Chip } from "../controls/Chip";
import { useStrings } from "../strings";
import { ChipRow } from "./ChipRow";
import { VENUE_CHIPS } from "./explore.constants";
import { VenuePicker } from "./VenuePicker";

type Props = {
  venues: Venue[];
  selected: string[];
  /** Adds the venue to the chosen ones, or takes it out. */
  onVenue: (venue: string) => void;
  onAllVenues: () => void;
};

/** The venue filter: "all", the main venues as chips, and the rest in a picker. */
export function VenueChips({ venues, selected, onVenue, onAllVenues }: Props) {
  const { explore } = useStrings();
  const [pickerOpen, setPickerOpen] = useState(false);
  const chips = venueChips(venues, selected, VENUE_CHIPS);
  return (
    <>
      <ChipRow label={explore.venues} role="group">
        <Chip label={explore.allVenues} selected={selected.length === 0} kind="checkbox" onPress={onAllVenues} />
        {chips.map((venue) => (
          <Chip key={venue} label={venue} selected={selected.includes(venue)} kind="checkbox" onPress={() => onVenue(venue)} />
        ))}
        {venues.length > VENUE_CHIPS ? (
          <Chip label={explore.moreVenues(venues.length)} selected={false} kind="action" onPress={() => setPickerOpen(true)} />
        ) : null}
      </ChipRow>
      {pickerOpen ? <VenuePicker venues={venues} selected={selected} onToggle={onVenue} onClose={() => setPickerOpen(false)} /> : null}
    </>
  );
}
