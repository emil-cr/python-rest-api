CREATE UNIQUE INDEX sprints_single_active ON sprints (state) WHERE state = 'active';
