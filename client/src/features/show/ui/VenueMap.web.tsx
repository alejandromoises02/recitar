import { View } from "react-native";
import { iframeStyle, styles } from "./VenueMap.styles";

/** `url` is null while the venue's location is still loading: the frame keeps its place, empty. */
type Props = { url: string | null; label: string };

/** The venue on Google's embedded map; its own links open Google Maps in another tab. */
export function VenueMap({ url, label }: Props) {
  return (
    <View style={styles.frame}>
      {url === null ? null : (
        <iframe src={url} title={label} loading="lazy" referrerPolicy="no-referrer-when-downgrade" style={iframeStyle} />
      )}
    </View>
  );
}
