export type RoadworkFeature = GeoJSON.Feature<GeoJSON.LineString, {
  id: string | number
  source_published_at?: string | null
}>

export function findRoadworkFeature(features: RoadworkFeature[], id: string): RoadworkFeature | undefined {
  return features.find(feature => String(feature.properties.id) === id)
}
