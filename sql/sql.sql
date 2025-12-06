-----------------------------------
-- seasons.csv
-----------------------------------
CREATE TABLE seasons (
    year INT PRIMARY KEY,
    url  TEXT
);

-----------------------------------
-- circuits.csv
-- circuitId,circuitRef,name,location,country,lat,lng,alt,url
-----------------------------------
CREATE TABLE circuits (
    circuitId   INT PRIMARY KEY,
    circuitRef  TEXT,
    name        TEXT,
    location    TEXT,
    country     TEXT,
    lat         DOUBLE PRECISION,
    lng         DOUBLE PRECISION,
    alt         DOUBLE PRECISION,
    url         TEXT
);

-----------------------------------
-- status.csv
-- statusId,status
-----------------------------------
CREATE TABLE status (
    statusId INT PRIMARY KEY,
    status   TEXT
);

-----------------------------------
-- constructors.csv
-- constructorId,constructorRef,name,nationality,url
-----------------------------------
CREATE TABLE constructors (
    constructorId   INT PRIMARY KEY,
    constructorRef  TEXT,
    name            TEXT,
    nationality     TEXT,
    url             TEXT
);

-----------------------------------
-- drivers.csv
-- driverId,driverRef,number,code,forename,surname,dob,nationality,url
-----------------------------------
CREATE TABLE drivers (
    driverId     INT PRIMARY KEY,
    driverRef    TEXT,
    number       INT,         -- อนุญาตเป็น NULL ได้
    code         TEXT,
    forename     TEXT,
    surname      TEXT,
    dob          DATE,
    nationality  TEXT,
    url          TEXT
);

-----------------------------------
-- races.csv
-- raceId,year,round,circuitId,name,date,time,url,
-- fp1_date,fp1_time,fp2_date,fp2_time,fp3_date,fp3_time,
-- quali_date,quali_time,sprint_date,sprint_time
-----------------------------------
CREATE TABLE races (
    raceId      INT PRIMARY KEY,
    year        INT REFERENCES seasons(year),
    round       INT,
    circuitId   INT REFERENCES circuits(circuitId),
    name        TEXT,
    date        DATE,
    time        TIME,
    url         TEXT,
    fp1_date    DATE,
    fp1_time    TIME,
    fp2_date    DATE,
    fp2_time    TIME,
    fp3_date    DATE,
    fp3_time    TIME,
    quali_date  DATE,
    quali_time  TIME,
    sprint_date DATE,
    sprint_time TIME
);

-----------------------------------
-- constructor_results.csv
-- constructorResultsId,raceId,constructorId,points,status
-----------------------------------
CREATE TABLE constructor_results (
    constructorResultsId INT PRIMARY KEY,
    raceId       INT REFERENCES races(raceId),
    constructorId INT REFERENCES constructors(constructorId),
    points       DOUBLE PRECISION,
    status       TEXT
);

-----------------------------------
-- constructor_standings.csv
-- constructorStandingsId,raceId,constructorId,points,position,positionText,wins
-----------------------------------
CREATE TABLE constructor_standings (
    constructorStandingsId INT PRIMARY KEY,
    raceId       INT REFERENCES races(raceId),
    constructorId INT REFERENCES constructors(constructorId),
    points       DOUBLE PRECISION,
    position     INT,
    positionText TEXT,
    wins         INT
);

-----------------------------------
-- driver_standings.csv
-- driverStandingsId,raceId,driverId,points,position,positionText,wins
-----------------------------------
CREATE TABLE driver_standings (
    driverStandingsId INT PRIMARY KEY,
    raceId    INT REFERENCES races(raceId),
    driverId  INT REFERENCES drivers(driverId),
    points    DOUBLE PRECISION,
    position  INT,
    positionText TEXT,
    wins      INT
);

-----------------------------------
-- results.csv
-- resultId,raceId,driverId,constructorId,number,grid,position,
-- positionText,positionOrder,points,laps,time,milliseconds,
-- fastestLap,rank,fastestLapTime,fastestLapSpeed,statusId
-----------------------------------
CREATE TABLE results (
    resultId       INT PRIMARY KEY,
    raceId         INT REFERENCES races(raceId),
    driverId       INT REFERENCES drivers(driverId),
    constructorId  INT REFERENCES constructors(constructorId),
    number         INT,
    grid           INT,
    position       TEXT,
    positionText   TEXT,
    positionOrder  INT,
    points         DOUBLE PRECISION,
    laps           INT,
    time           TEXT,
    milliseconds   BIGINT,
    fastestLap     INT,
    rank           INT,
    fastestLapTime TEXT,
    fastestLapSpeed DOUBLE PRECISION,
    statusId       INT REFERENCES status(statusId)
);

-----------------------------------
-- sprint_results.csv
-- resultId,raceId,driverId,constructorId,number,grid,position,
-- positionText,positionOrder,points,laps,time,milliseconds,
-- fastestLap,fastestLapTime,statusId
-----------------------------------
CREATE TABLE sprint_results (
    resultId       INT PRIMARY KEY,
    raceId         INT REFERENCES races(raceId),
    driverId       INT REFERENCES drivers(driverId),
    constructorId  INT REFERENCES constructors(constructorId),
    number         INT,
    grid           INT,
    position       TEXT,
    positionText   TEXT,
    positionOrder  INT,
    points         DOUBLE PRECISION,
    laps           INT,
    time           TEXT,
    milliseconds   BIGINT,
    fastestLap     INT,
    fastestLapTime TEXT,
    statusId       INT REFERENCES status(statusId)
);

-----------------------------------
-- lap_times.csv
-- raceId,driverId,lap,position,time,milliseconds
-----------------------------------
CREATE TABLE lap_times (
    raceId       INT REFERENCES races(raceId),
    driverId     INT REFERENCES drivers(driverId),
    lap          INT,
    position     INT,
    time         TEXT,
    milliseconds INT,
    PRIMARY KEY (raceId, driverId, lap)
);

-----------------------------------
-- pit_stops.csv
-- raceId,driverId,stop,lap,time,duration,milliseconds
-----------------------------------
CREATE TABLE pit_stops (
    raceId       INT REFERENCES races(raceId),
    driverId     INT REFERENCES drivers(driverId),
    stop         INT,
    lap          INT,
    time         TIME,
    duration     NUMERIC(10,3),  -- "26.898"
    milliseconds INT,
    PRIMARY KEY (raceId, driverId, stop)
);

-----------------------------------
-- qualifying.csv
-- qualifyId,raceId,driverId,constructorId,number,position,q1,q2,q3
-----------------------------------
CREATE TABLE qualifying (
    qualifyId     INT PRIMARY KEY,
    raceId        INT REFERENCES races(raceId),
    driverId      INT REFERENCES drivers(driverId),
    constructorId INT REFERENCES constructors(constructorId),
    number        INT,
    position      INT,
    q1            TEXT,
    q2            TEXT,
    q3            TEXT
);