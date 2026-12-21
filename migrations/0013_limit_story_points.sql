ALTER TABLE stories
ADD CONSTRAINT stories_valid_points
CHECK (story_points IN (1, 2, 3, 5, 8, 13, 20));
