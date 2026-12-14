# One detected face: where it is, who it is, and whether it looks live.

# Face box in pixel coordinates of the source image.
vision_msgs/BoundingBox2D bbox

# Registered name, or "unknown" if no enrolled face is close enough.
string identity

# Embedding distance to the closest enrolled face (lower = more similar).
# -1.0 when the database is empty.
float32 match_distance

# Age of the identification in seconds: 0.0 if this frame was identified itself, above 0 if the name and
# distance were reused from an earlier frame (see identity_reuse_s of the recognition node).
float32 identity_age_s

# Probability that the face is real (0..1). -1.0 until the anti-spoofing node has scored it, and for
# faces that are too_far.
float32 liveness_score

# liveness_score >= the anti-spoofing node's threshold. Always false when too_far.
bool is_live

# The face is narrower than the anti-spoofing node's min_liveness_face_px: too small to judge, so it is
# neither live nor a spoof, and it does not count in the attendance vote.
bool too_far
