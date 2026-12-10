# One detected face: where it is, who it is, and whether it looks live.

# Face box in pixel coordinates of the source image.
vision_msgs/BoundingBox2D bbox

# Registered name, or "unknown" if no enrolled face is close enough.
string identity

# Embedding distance to the closest enrolled face (lower = more similar).
# -1.0 when the database is empty.
float32 match_distance

# Probability that the face is real (0..1). -1.0 until the anti-spoofing node has scored it.
float32 liveness_score

# liveness_score >= the anti-spoofing node's threshold.
bool is_live
