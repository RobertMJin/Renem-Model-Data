MODEL ARCHIVE
Created February 28, 2024

Publication
Earll, M.M.,Henson, W.R., Evaluating Seawater Intrusion Forecast Uncertainty under 
Climate Change in the Pajaro Valley, California :  Journal of Hydrology 
https://doi.org/10.5066/P9LWQX18

Data Release & Model Archive
Earll, M.M., Muesel,C., Lockwood, B., Boyce, S., Evaluating Seawater Intrusion Forecast Uncertainty under 
Climate Change in the Pajaro Valley, California : Model Archive
U.S. Geological Survey data release 
https://doi.org/10.5066/P9LWQX18

MODEL ARCHIVE
-------------

Archive created: 2024-01-28


        Description: 
        -----------
        The underlying directories contain the input and output files
        for the MODFLOW-OWHM (Boyce and others, 2020; 2021) simulations
        described in the report, input data files for the PEST++ Version 5.0
        (Whites and others, 2020), forecast uncertainty analysis and pre- and 
        post-processing python scripts, and the source codes.
        
        Descriptions of the data in each subdirectory are given to 
        facilitate understanding of this model archive. This readme file is 
        an overview of the model archive and provides detailed information
        about select files. Each directory and subdirectory in the model
        archive contains a readme file. These readme files contain detailed 
        information regarding the individual files in that directory. s
        File descriptions provided for select files are given to provide 
        additional information that may be of use for understanding this 
        model archive. 
        
        Four model data sets that compose the Pajaro Valley Hydrologic
        model are archived for this groundwater study. One historical transient-state 
        simulation from 1963-2021, and three future climate scenario simulations
        from 2013-2099 representing an average, a wet, and a dry climate compose the
        Pajaro Valley Hydrologic model archive described in the accompanying
        journal article (https://doi.org/10.5066/P94W41EL).

        Support is provided for correcting errors in the data release and 
        clarification of the modeling conducted by the U.S. Geological Survey. 
        Users are encouraged to review the complete journal article that describes
        the model ( model documentation) to understand the purpose, 
        construction, and limitations of this model.
    
    System requirements:
    --------------------
        The models require at least 500 MB of memory and have been run 
        successfully on 64-bit Windows 10 Enterprise OS.  

    Optional system requirements:
    -----------------------------     
        Python version 3.9 and the NumPy, FloPy, Pandas, and Matplotlib packages need 
        to be installed in order to use the post-processing scripts that generate figures
        included in the journal article. Python version 2.7 is used to run the PEST++ 
        historical calibration and forecast uncertainty analysis model included in 
        this archive (./bin/python/Python27_64). The python pre- and post-processing 
        scripts have been included for convenience and are not required to post-process 
        model results. The calibrated model and scenarios can be pre- and post-processed 
        using standard MODFLOW or user-preferred post-processing utilities.

    
    Reconstruction of data release from online data release archive files:
    ----------------------------------------------------------------------
        This data release is available from:

            https://doi.org/10.5066/P9LWQX18
    
        The highest-level directory structure of the original data release is:
        
            PVHM2024\
                ancillary
                bin
                georef
                model
                output
                source

        The models will run successfully only if the correct directory 
        structure is restored. The model archive is broken into several pieces 
        to reduce the likelihood of download timeouts. Small files (readme.txt 
        and modelgeoref.txt) are available as uncompressed files at the upper 
        level. All other files are zipped at the subdirectory level. For 
        example, the files in the "georef" subdirectory are zipped into a zip 
        file named "georef.zip". All zip files should be unzipped into a 
        directory with the same name as the zip file name without the .zip 
        extension. 

        The data release archive files need to be extracted into the original 
        directory structures for the model to run correctly. The model 
        depends on the model, bin, and output folders all being extracted into 
        the same top-level folder. To properly assemble the model archive 
        from archive files:
        
        1) Create the directory .\PVHM2024\
        2) Download the data release archive files (.zip files) into this 
           directory
        3) Uncompress each zip file placing the contents of the zip files into 
           the following subdirectories:
           
            zip file name                       place contents in
            --------------------------------------------------------------
            ancillary.zip                       .\PVHM2024\ancillary\
            bin.zip                             .\PVHM2024\bin\
            georef.zip                          .\PVHM2024\georef\
            model.zip                           .\PVHM2024\model\
            output.zip                          .\PVHM2024\output\
            source.zip                          .\PVHM2024\source\    

    Running the model:
    -----------------
        The Pajaro Valley Hydrologic model (PVHM) simulations are a 
        transient model and can be run with the Run_One_Water.bat file found 
        in the .\model\model.historical,.\model\model.CCSM4forecast, 
        .\model.CNRMforecast, and .\model.MIROCforecast directories. The files that are 
        shared by all models are in the .\externalfiles directory, and the files 
        shared by the climate forecast models are in the .\externalclimateforecastfiles.
        Output for the transient state models will be created in the 
        .\output\outputhistorical,.\output\outputCCSM4forecast,
        .\output\outputCNRMforecast, and.\output\outputMIROCforecast subdirectory.
        
        PEST++ was used for the calibration of the historical PVHM and for the
        first-order second moment uncertainty analysis of the climate scenarios.
        Run PVHM in conjunction with PEST++ by running the double-clicking the
        runPest.bat batch file in the .\ancillary\pestpp subdirectory. This will 
        call the PEST control file and run the PVHM using Pest_One_Water.bat
        Output from PEST++ is created in the .\ancillary\pestpp\saved_pestpp_output 
        subdirectory. In addition, model output from the forward run is saved to the
        .\ancillary\output subdirectory during PEST run. The final PEST++ output from
        the historical calibration and the FOSM uncertainty analysis is saved in the
        .\ancillary\pestpp\saved_pestpp_output\SAVE subdirectory.
        
        Note:  PEST++ uses model output from the forward run in the .\output 
        subdirectory to be able to run PEST++ with the runPest.bat file. If output
        folder is empty then the model needs to be run once to generate output 
        prior to running PEST++. 
        
        PEST++ control file, PVHM_pest.pst (historical) and PVHM_pest_forecast.pst
        (climate forecast model), is used for calibration and uncertainty analysis of 
        PVHM. Note: a single input file is provided. For calibration set  NOPTMAX > 0,
        for a forward run set NOPTMAX = 0, and for  the FOSM uncertainty analysis set 
        NOPTMAX = -1 to create a Jacobian.
        
        The First-Order Second Moment (FOSM) forecast uncertainty analysis requires the
        the generation of the Jacobian, so the model must be run 206 times (the number 
        of parameters). The output from each scenario is saved in the
        \saved_pestpp_output\SAVE folder in the PEST++ ancillary folder for each model. 
        The PEST control files are set to NOMAX = 0 for a single forward run. All the
        model scenarios share files that are held by the PEST++ application during
        runtime.  Therefore, the PEST++ climate models must be run separately in the
        current folder structure. To run the models simultaneously, copy the model
        subdirectory and external shared files to separate folders. 
        
    MODFLOW-OWHM
        Each simulation has a name, listed below, which has an associated name 
        file used to run the corresponding simulation. When MODFLOW-OWHM is
        invoked, a single prompt is issued for the name file that specifies 
        the input files to be used in the simulation, as well as, the output 
        files that are created. Responding to this prompt with the name file 
        listed below will initiate the corresponding simulation.
        
        Note: The output for these models is written directly to the output 
        directory. Running the model will overwrite the existing files.

        The MODFLOW-OWHM simulations that are documented can be run by opening 
        a command line/terminal navigating to the model subdirectory and 
        typing
            ..\..\bin\MODFLOW-OWHM.exe <sim_name>.nam
        
        The simulations can also be run by using the batch file included in
        each simulation directory. Just double click on the <sim_name>.bat to
        start the simulation
        
    Files and folders:
    ------------------
    The files and folders contained in this archive are described below.
    Additional details about files and subdirectories can be found in 
    readme.txt files located within each subdirectory in this archive:
    
     \PVHM2024\
    
        1.  .\modelgeoref.txt: File containing the four corners of the model 
            domain in decimal degrees. Model data files are in NAD 1983 UTM Zone 10N,
            in meters. The upper left corner of the model area corresponds 
            to the upper left corner of row 1, column 1 in the model.
            
        2.  .\readme.txt: This file documents the structure of the model 
            archive and provides instructions on how to run the model 
            simulations.

       3.   \ancillary\
    
           .\PESTpp\: Directory that contains a copy of the updated and extended historical 
                      Pajaro Valley Hydrologic Model calibration and 3 future climate scenarios 
                      First-Order Second Moment (FOSM) uncertainty analysis results using PEST++ version 5.0.
                    
                      Note: Python is used in conjunction with PEST++ for these models. 
                      Python 2.7 is in ./bin/python/Python27_64 is used to process
                      the scripts included in this model archive. The python 
                      processing scripts are called by PEST++ to update simulated estimates.
              
            Directories
            -----------
            externalfiles:                this directory contains common (shared) input files that all model versions of the 
                                          Pajaro Valley Hydrologic Model (PVHM) share
                     Files
                     -----
                     Allu_cl_pc_lay2.txt:         texture array for the multiplier package  
                     Allu_pc_lay1.txt:            texture array for the multiplier package
                     ar_cl_pc_lay4.txt:           texture array for the multiplier package
                     ar_low_pc_lay5.txt:          texture array for the multiplier package
                     ar_up_pc_lay3.txt:           texture array for the multiplier package
                     CROP_NAMES.txt:              names of crops for the farm process pacakge
                     DrnCells_AllReturnFlow.drt:  MODFLOW-OWHM drain package input file         
                     FARM_WELLS.txt:              farm supply wells for the demand-driven farm process
                     lay1newabc_CF_zone.txt:      texture array for the multiplier package
                     lay1newabc_UC_zone.txt:      texture array for the multiplier package
                     lay2_top_al_cl.txt:          Discretization (DIS) package TOP input for layer 2
                     lay3new_CF_zone.txt:         texture array for the multiplier package
                     lay3new_UC_zone.txt:         texture array for the multiplier package
                     lay3_up_ar_top.txt:          Discretization (DIS) package TOP input for layer 3
                     lay4_up_ar_cl_top.txt:       Discretization (DIS) package TOP input for layer 4
                     lay5_lo_ar_top.txt:          Discretization (DIS) package TOP input for layer 5
                     lay6new_CF_zone.txt:         texture array for the multiplier package
                     lay6new_UC_zone.txt:         texture array for the multiplier package
                     lay6_base.txt:               Discretization (DIS) package BOTM input for layer 6
                     lay6_top.txt:                Discretization (DIS) package TOP input for layer 6
                     LU2011_CDS.txt:              land use array for year 2011
                     LU2012_CDS.txt:              land use array for year 2012
                     LU2013_CDS.txt:              land use array for year 2013
                     LU2014_CDS.txt:              land use array for year 2014
                     LU2015_CDS.txt:              land use array for year 2015
                     LU2016_CDS.txt:              land use array for year 2016
                     LU2017_CDS.txt:              land use array for year 2017
                     LU2018_CDS.txt:              land use array for year 2018
                     LU2019.txt:                  land use array for year 2019
                     LU2020.txt:                  land use array for year 2020
                     LU2021.txt:                  land use array for year 2021
                     LU2022.txt:                  land use array for year 2022
                     lu_1970c.txt:                land use array for year 1970
                     lu_1989.txt:                 land use array for year 1989
                     lu_1991.txt:                 land use array for year 1991
                     lu_1993a.txt:                land use array for year 1993
                     lu_1997.txt:                 land use array for year 1997
                     lu_2000.txt:                 land use array for year 2000
                     lu_2006.txt:                 land use array for year 2006
                     lu_2006_cds.txt:             land use array for year 2006 with CDS
                     lu_2009_cds.txt:             land use array for year 2009 with CDS
                     MNW2_Updated.mnw2:           MODFLOW-OWHM multi-node well 2 package input file
                     PCG2.txt:                    MODFLOW-OWHM PCG package solver input file
                     pur_pc_lay6.txt:             texture array for the multiplier package
                     PVHM.lpf:                    MODFLOW-OWHM layer property flow package input file
                     PVHM_HYDMOD.hyd              MODFLOW-OWHM HYDMOD package input file
                     PVHM_MULT.txt                MODFLOW-OWHM multiplier package input file
                     PVHM_N1.zon                  MODFLOW-OWHM zone package input file
                     PVHM_sfr_BCM_Feed.sfr        MODFLOW-OWHM streamflow-routing package input file
                     PVHM_subbasins_byAq_SWI.zon: zone file for processing zone budget
                     pvmf2k_hfm_top.txt:          Discretization (DIS) package BOTM input for layer 1
                     surrgo_soils_FMP.txt:        soil type array input for FMP
                     Zayante_all_LY6.hfb:         MODFLOW-OWHM HFB6 - Horizontal Flow Barrier Package input file
                     zone_lay1abc.txt:            zone array for the MODFLOW-OWHM zone file
                     zone_lay1b.txt:              Basic (BAS) package IBOUND input for layer 1
                     zone_lay2ab.txt:             Basic (BAS) package IBOUND input for layer 2 & zone array for the MODFLOW-OWHM zone file
                     zone_lay3a.txt:              Basic (BAS) package IBOUND input for layer 3
                     zone_lay3a_ADJC.txt:         zone array for the MODFLOW-OWHM zone file
                     zone_lay4b.txt:              Basic (BAS) package IBOUND input for layer 4 & zone array for the MODFLOW-OWHM zone file
                     zone_lay5a.txt:              Basic (BAS) package IBOUND input for layer 5
                     zone_lay5ab.txt:             zone array for the MODFLOW-OWHM zone file
                     zone_lay6a.txt:              Basic (BAS) package IBOUND input for layer 6 & zone array for the MODFLOW-OWHM zone file
                     farms_cds_id.txt             array for farm locations for historical calibrated model
                     PVHM.pvl                     MODFLOW-OWHM parameter value package input file
                     SW_Loss_Irrig_Frac.txt:      surface water loss fraction from irrigation list input for FMP
                     SW_Loss_Precip_Frac.txt:     surface water loss fraction from precipitation list input for FMP

            externalclimateforecastfiles: this directory contains common (shared) input files that all forecast models share 

                     Files
                     -----
                     ADDED_DEMAND_OFF.txt:              added demand to simulate ASR infiltration basin 
                     ADDED_DEMAND_ON_Hark.txt:          added demand to simulate ASR infiltration basin 
                     ADDED_DEMAND_ON_HarkWat.txt:       added demand to simulate ASR infiltration basin 
                     ADDED_DEMAND_TFR.txt:              transient file reader input file for added demand to simulate ASR infiltration basin   
                     BMP_SRD_TFR_NEW.txt:               transient file reader input file for semi-routed deliveries 
                     Dates_SP.csv:                      conversion from dates to stress periods for zone budget script
                     Domestic_wells_Future.wel:         MODFLOW-OWHM well package input file
                     Domestic_Well_Pumpage.txt:         domestic well pumpage input for the well package
                     DrnCells_All.drt:                  MODFLOW-OWHM drain package input file
                     FARM_ID_2021.txt:                  array for farm locations
                     FEI_PVHM.txt:                      fraction irrigation loss to evaporation input for the farm process (FMP)
                     FTR_PVHM.txt:                      fraction transpiration per crop input for the farm process (FMP)
                     Future_SLR_GHB50.txt:              future sea level rise for offshore general head boundary from 
                                                        CanESM2 50% projection,0 m MSL = 0.904 m NAVD88, Monterrey Station
                     GHB233H1.txt:                      groundwater levels from onshore general head boundary well
                     GHB333H1.txt:                      groundwater levels from onshore general head boundary well
                     GHBCWD10.txt:                      groundwater levels from onshore general head boundary well
                     GHBCWD12_6.txt:                    groundwater levels from onshore general head boundary well
                     GHBCWD_BLK.txt:                    groundwater levels from onshore general head boundary well
                     GHBSCA1A_6.txt:                    groundwater levels from onshore general head boundary well
                     GHBSCA1B_5.txt:                    groundwater levels from onshore general head boundary well
                     GHBSCA1C_3.txt:                    groundwater levels from onshore general head boundary well
                     GHB_12D1.txt:                      groundwater levels from onshore general head boundary well
                     GHB_16D1.txt:                      groundwater levels from onshore general head boundary well
                     GHB_4L1.txt:                       groundwater levels from onshore general head boundary well
                     GHB_CWD3.txt:                      groundwater levels from onshore general head boundary well
                     GHB_MWA_1.txt:                     groundwater levels from onshore general head boundary well
                     HOB_Forecastv5.txt:                MODFLOW-OWHM head observation package input file                
                     IRRIGATION_PVHM_BMP.txt:           irrigation flag input for farm process (FMP) 
                     Kc_Crop_Coef_PVHM_BMP.txt:         transient file reader input file for crop coefficient
                     MNW2_FWEL_Feed_Future.txt:         farm supply well input for FMP demand driven wells
                     MNW2_FWEL_Feed_Idle_Future.txt:    idle well file without pumping for the multi-node well package
                     MNW2_MnI_Feed_Future.txt:          municipal well pumpage file for the multi-node well package
                     OFE_Blocks_PVHM_BMP.txt:           irrigation efficiency with irrigation flag 
                     PVHM.bas:                          MODFLOW-OWHM basic package input file
                     PVHM.dis:                          MODFLOW-OWHM discretization package input file
                     PVHM.pvl:                          MODFLOW-OWHM parameter value package input file
                     PVHM_2013_2100_heads.oc:           MODFLOW-OWHM output control package input file
                     PVHM_LU_TFR.txt:                   transient file reader input file for land use 
                     S600002L01.txt:                    starting head array for layer 1 in the Basic package
                     S600002L02.txt:                    starting head array for layer 2 in the Basic package
                     S600002L03.txt:                    starting head array for layer 3 in the Basic package
                     S600002L04.txt:                    starting head array for layer 4 in the Basic package
                     S600002L05.txt:                    starting head array for layer 5 in the Basic package
                     S600002L06.txt:                    starting head array for layer 6 in the Basic package
                     semi_route_deliv_cds_new_All.txt:  semi-routed deliveries from SFR segment and reach to farm receiving delivery
                     semi_route_deliv_cds_new_Hark.txt: semi-routed deliveries from SFR segment and reach to farm receiving delivery for ASR pond
                     semi_route_deliv_noncds_new.txt:   semi-routed deliveries from SFR segment and reach to farm receiving delivery
                     WaterBanking_TFR_IXJ.txt:          waterbanking file for representation of MARR
                     GHB_2014_2100_NEW_SWI.txt          MODFLOW-OWHM general head boundary package input file
                
                ./externalclimateforecastfiles/calibration
                     Files
                     -----
                     OBS_INFO.db:                     observation sql database
                     PajaroStreamFlowObsv.xlsx:       excel spreadsheet with streamflow observations for PEST++ calibration
                     
                ./externalclimateforecastfiles/templates
                     Files
                     -----
                     DrnCells_All_PVHM.tpl:           PEST++ template file for the drain return flow package
                     EFFICIENCY_TFR_PVHM.tpl:         PEST++ template file for the farm management process 
                                                      on farm efficiency input file
                     GHB_Offshorev2.tpl:              PEST++ template file for general head boundary package
                     KC_SFAC_PVHM_63_Present.tpl:     PEST++ template file for the farm management process 
                                                      crop coefficient transient file reader input file
                     MNW2_Updated.tpl:                PEST++ template file for calibration of agricultural 
                                                      pumping by skin factor
                     MULT_PVHM.tpl:                   PEST++ template file for multiplier package
                     PVal_PVHM.tpl:                   PEST++ template file for PVAL input files
                     PVHM_DIFF.ins:                   PEST++ instruction file for differencing heads
                     SFR_PVHM.tpl:                    PEST++ template file for streamflow routing package
                     SW_Loss_Irrig_Frac.tpl:          PEST++ template file for the farm management process 
                                                      surface water loss fraction from irrigation input file
                     SW_Loss_Precip_Frac.tpl:         PEST++ template file for the farm management process 
                                                      surface water loss fraction from precipitation input 
													  
            model.historical:             this directory contains input files for the historical Pajaro Valley Hydrologic Model (PVHM) 
                                          update and extension calibration.
                     Files
                     -----
                     Domestic_wells_2018_TABv2.wel:       feedfile input to the Farm Management Process (FMP) 
                                                          that specifies well name, location, and water balance
                                                          subregion that wells irrigated through the simulation period
                     Domestic_Well_Pumpage.txt            
                     PVHM.bas:                            MODFLOW-OWHM basic package input file for PVHM
                     PVHM.dis:                            MODFLOW-OWHM discretization package input file for PVHM
                     FMP_PVHM.fmp:                        MODFLOW-OWHM 2.1.0 farm management process input file 
                                                          for PVHM
                     HOB_NEWDATUMv3.hob:                  MODFLOW-OWHM head observation package input file for PVHM
                     PVHM_1967_2018.nam:                  MODFLOW-OWHM name file for PVHM
                     PVHM_Heads_selectSP.oc:              MODFLOW-OWHM output control package input file for PVHM
                                                          
                     PVHM_pest.pst:                       PEST++ control file for calibration and sensitivity analysis of 
                                                          PVHM. Note: a single input file is provided. For calibration set 
                                                          NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                          FOSM uncertainty analysis set NOPTMAX = -1.
                     PVHM_HYDMOD.hyd:                     MODFLOW-OWHM HYDMOD observation process input file for PVHM
                     
                     
                     Scripts
                     -------
                     Pest_One_Water.bat:                  windows batch script to run the forward model.
                     runPest.bat:                         windows batch script to run PEST++ calibration.
                     Process_Observation_And_HYDMOD.py    python file called by Pest_One_Water.bat. This script 
                                                          builds PEST++ instruction and observation file using 
                                                          stream observations and HYDMOD results. 
                     Hob_Head_Difference.py               python file called by Pest_One_Water.bat. This script 
                                                          builds PEST++ instruction and observation of hob pairs
                                                          to difference using HOB output.
                     FMP_FDS_Pumpage_Volume.py            python file called by Pest_One_Water.bat. This script 
                                                          reads the FDS.OUT file and calculates the volume of 
                                                          water extracted during a year.
                     
                     Directories
                     -----------
                     arrays
                       BCM_PET:                           potential evapotranspiration arrays from basin characterization model (BCM)
                       BCM_PPT:                           precipitation arrays from basin characterization model (BCM)
                       InitialHeads:                      initial heads for historical model from steady state
                       PRISM_2km_data:                    PRISM arrays for historical climate precipitation
                       PVHM_hist_outputs_pet:             PRISM arrays for historical climate evapotranspiration

                     calibration:                         this directory contains model input files written by PEST++ 
                                                          during calibration and sensitivity analysis.
                        Files
                        -----
                        DrnCells_AllReturnFlow.drt:      MODFLOW-OWHM drain package input file
                        Efficiency_TFR_PVHM.txt:         transient file reader input file for farm efficiency  scale factor
                        GHB_1967_2018v2.ghb:             MODFLOW-OWHM general head bounday package input file
                        KC_SFAC_PVHM_63_Present.txt:     transient file reader input file for crop coefficient scale factor
                        MNW2_Updated.mnw2:               MODFLOW-OWHM multi-node well 2 package input file
                        OBS_INFO.db:                     observation sql database
                        PVHM.pvl:                        MODFLOW-OWHM parameter value package input file
                        PVHM_DIFF.obs:                   head difference observations
                        PVHM_DIFF.sim:                   head difference simulated
                        PVHM_MULT.txt:                   MODFLOW-OWHM multiplier file
                        PVHM_sfr_BCM_Feed.sfr:           MODFLOW-OWHM streamflow-routing package input file
                        SFR_OBS.obs:                     streamflow routing observations
                        SFR_OBS.sim:                     streamflow routing simulated
                        SFR_OBSHOB.sim:                  hydrographs for head observation package
                        SW_Loss_Irrig_Frac.txt:          surface water loss fraction from irrigation list input for FMP
                        SW_Loss_Precip_Frac.txt:         surface water loss fraction from precipitation list input for FMP
                        head_diff_PVHM.xlsx:             excel spreadsheet with head observations for PEST++ calibration
                        Metered_Wells_Production_
                            By_WBS_and_Date_Range.xlsx:  excel spreadsheet with agricultural pumpage observations for PEST++ calibration
                        PajaroStreamFlowObsv.xlsx:       excel spreadsheet with streamflow observations for PEST++ calibration
                        Reported_Pumpage_FDS.txt:        simulation file from PEST++ of the agricultural pumpage observations
                        SFR_OBS.instr:                   instruction file for PEST++ to process streamflow observations

                     FMP:                                 directory that contains external array and list inputs to the farm 
                                                          management process input file for PVHM
                        Files
                        -----
                        ET_Ref_TFR.txt:                  transient file reader input file for reference evapotranspiration scale factor
                        FEI_PVHM.txt:                    fraction irrigation loss to evaporation input for the farm process (FMP)
                        FTR_PVHM.txt:                    fraction transpiration per crop input for the farm process (FMP)
                        IRRIGATION_PVHM_NEW.txt:         irrigation flag input for farm process (FMP) 
                        Kc_Crop_Coef_PVHM_NEW.txt:       crop coefficient with irrigation flag for the farm process package
                        NRD_PVHM.txt:                    non-routed deliveries input for the farm process package
                        OFE_Blocks_PVHM_NEW.txt:         irrigation efficiency with irrigation flag 
                        Precip_TFR.txt:                  transient file reader input file for precipitation scale factor
                        PVHM_LU_TFR.txt:                 transient file reader input file for land use 
                        semi_route_deliv_cds_new.txt:    semi-routed deliveries from SFR segment and reach to farm receiving delivery
                        semi_route_deliv_noncds_new.txt: semi-routed deliveries from SFR segment and reach to farm receiving delivery
                        SRD_TFR_New.txt:                 transient file reader input file for semi-routed delivery

                     output:                              directory that contains PVHM model output
                        Files
                        -----
                        Budget.txt:                       MODFLOW-OWHM budget output
                        cmd_output.txt:                   MODFLOW-OWHM PVHMH command file
                        Hydfmt.in:                        HYDMOD input file
                        Subbasins_juris_SWI.in:           zone budget file for ZONEBUDGET version 3.01
                        HistorialZoneBudgetSWI.out.2.csv: ZONEBUDGET version 3.01 output for PVHM
                        HistorialZoneBudgetSWI.out.log:   ZONEBUDGET version 3.01 log for PVHM
                        o_strm.txt                        MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
                        FB_DETAILS.OUT:                   farm management process farm budget details output file 
                                                          for PVHM
                        FDS.OUT:                          farm management process farm demand supply summary output 
                                                          file for PVHM
                        pvhm_hyd.sav:                     binary HYDMOD observation output file 
                        PVHM_hyd.sth:                     HYDMOD output file for stream stage
                        PVHM_hyd.otf:                     HYDMOD output file for streamflow out of reach
                        PVHM_hyd.inf:                     HYDMOD output file for streamflow into reach  
                        PVHM_hyd.gwh:                     HYDMOD output file for hydrologic head
                        HOB.out:                          head observation output file from PVHM
                        cbcf.out:                         MODFLOW-OWHM binary cell budget output file for PVHM
                        PVHM.head:                        MODFLOW-OWHM binary head array output file for PVHM
                        PVHM_list.txt:                    MODFLOW-OWHM list file output for PVHM 
                        
                     saved_pestpp_output:                 directory for PEST++ output when the PVHM model
                                                          is in this directory
                        
                        Files
                        -----
                        PVHM_pest.iobj:                  PEST++ observation value file by iteration
                        PVHM_pest.ipar:                  PEST++ parameter value file by iteration
                        PVHM_pest.isen:                  PEST++ sensitivity value file by iteration
                        PVHM_pest.pfm:                   PEST++ output file
                        PVHM_pest.pst:                   PEST++ control file
                        PVHM_pest.rec:                   PEST++ output record file
                        PVHM_pest.rns:                   PEST++ binary file for temporary storage of "raw" run results
                        PVHM_pest.rst:                   PEST++ binary file containing restart information
                        PVHM_pest.sen:                   PEST++ output sensitivity value file
                        PVHM_pest.svd:                   PEST++ single value decomposition output file
                        PVHM_pest.upg.csv:               PEST++ upgrade vector output file
                        
                    saved_pestpp_output:                output directory that for PEST++ run results
                        
                        Files
                        -----
                        PVHM_pest.iobj:                  PEST++ observation value file by iteration
                        PVHM_pest.ipar:                  PEST++ parameter value file by iteration
                        PVHM_pest.isen:                  PEST++ sensitivity value file by iteration
                        PVHM_pest.pfm:
                        PVHM_pest.pst:                   PEST++ control file
                        PVHM_pest.rec:                   PEST++ output record file
                        PVHM_pest.rns:                   PEST++ binary file for temporary storage of "raw" run results
                        PVHM_pest.rst:                   PEST++ binary file containing restart information
                        PVHM_pest.sen:                   PEST++ sensitivity value file by iteration
                        PVHM_pest.svd:                   PEST++ single value decomposition output file
                        PVHM_pest.upg.csv:               PEST++ upgrade vector output file
                        
                    saved_pestpp_output\SAVE:            directory that contains a saved copy of the PEST++
                                                         calibration sensitivity analysis for the PVHM model
                        Files
                        -----
                        PVHM_pest.iobj:                  PEST++ observation value file by iteration
                        PVHM_pest.ipar:                  PEST++ parameter value file by iteration
                        PVHM_pest.isen:                  PEST++ sensitivity value file by iteration
                        PVHM_pest.jcb:                   PEST++ Jacobian output file
                        pvhm_pest.par:                   PEST++ output parameter value file
                        PVHM_pest.par.usum.csv:          PEST++ output parameter uncertainty file 
                        PVHM_pest.parb:                  PEST++ output base parameter vale file for svd
                        PVHM_pest.post.cov:              PEST++ posterior covariance matrix
                        PVHM_pest.pst:                   PEST++ control file
                        pvhm_pest.rec:                   PEST++ output record file
                        pvhm_pest.rei:                   PEST++ residuals file
                        PVHM_pest.rid:                   PEST++ parameter-to-run id mapping
                        PVHM_pest.rmr:                   PEST++ output file
                        PVHM_pest.rnj:                   PEST++ binary file for temporary storage of "raw" run results                    
                        PVHM_pest.rns:                   PEST++ binary file for temporary storage of "raw" run results
                        pvhm_pest.rst:                   PEST++ binary file containing restart information
                        pvhm_pest.sen:                   PEST++ output sensitivity value file
                        PVHM_pest.svd:                   PEST++ single value decomposition output file
                        PVHM_pest.upg.csv:               PEST++ upgrade vector output file

                     tabfiles:                           folder containing tab file time series for PVHM input.
                        Files
                        -----
                        GHB233H1.txt:                    groundwater levels from onshore general head boundary well
                        GHB333H1.txt:                    groundwater levels from onshore general head boundary well
                        GHBCWD10.txt:                    groundwater levels from onshore general head boundary well
                        GHBCWD12_6.txt:                  groundwater levels from onshore general head boundary well
                        GHBCWD_BLK.txt:                  groundwater levels from onshore general head boundary well
                        GHBSCA1A_6.txt:                  groundwater levels from onshore general head boundary well
                        GHBSCA1B_5.txt:                  groundwater levels from onshore general head boundary well
                        GHB_12D1.txt:                    groundwater levels from onshore general head boundary well
                        GHB_16D1.txt:                    groundwater levels from onshore general head boundary well
                        GHB_4L1.txt:                     groundwater levels from onshore general head boundary well
                        GHB_CC51_3.txt:                  groundwater levels from onshore general head boundary well
                        GHB_CWD3.txt:                    groundwater levels from onshore general head boundary well
                        GHB_MWA_1.txt:                   groundwater levels from onshore general head boundary well
                        Historic_SLR_GHB.txt:            historical sea level rise from Monterrey station
                        MNW2_FWEL_Feed.txt:              farm supply well input for FMP demand driven wells
                        MNW2_FWEL_Feed_Idle.txt:         idle well file without pumping for the multi-node well package
                        MNW2_MnI_Feed.txt:               municipal well pumpage file for the multi-node well package
                        SFR_Diversions_Feed.txt:         timeseries file of diversions for the streamflow-routing package
                        SFR_Inflow_Feed.txt:             timeseries file of inflows for the streamflow-routing package

                     templates:                           directory that contains PEST++ template and instruction files for 
                                                          calibration and sensitivity analysis.
                        Files
                        -----
                        DrnCells_All_PVHM.tpl:           PEST++ template file for the drain return flow package
                        EFFICIENCY_TFR_PVHM.tpl:         PEST++ template file for the farm management process 
                                                         on farm efficiency input file
                        GHB_Offshorev2.tpl:              PEST++ template file for general head boundary package
                        KC_SFAC_PVHM_63_Present.tpl:     PEST++ template file for the farm management process 
                                                         crop coefficient transient file reader input file
                        MNW2_Updated.tpl:                PEST++ template file for calibration of agricultural 
                                                         pumping by skin factor
                        MULT_PVHM.tpl:                   PEST++ template file for multiplier package
                        PVal_PVHM.tpl:                   PEST++ template file for PVAL input files
                        PVHM_DIFF.ins:                   PEST++ instruction file for differencing heads
                        SFR_PVHM.tpl:                    PEST++ template file for streamflow routing package
                        SW_Loss_Irrig_Frac.tpl:          PEST++ template file for the farm management process 
                                                         surface water loss fraction from irrigation input file
                        SW_Loss_Precip_Frac.tpl:         PEST++ template file for the farm management process 
                                                         surface water loss fraction from precipitation input 
                        HOB_NEWDATUM_WEIGHT_v3.ins:      PEST++ instruction file for the head observation package simluated values
                        Reported_Pumpage_FDS.ins:        PEST++ instruction file for the agricultural pumpage simulated values
                        SFR_OBS.instr:                   PEST++ instruction file for the streamflow routing simulated values
                        
            model.CCSM4forecast:                          this directory contains input files for the CCSM4 
                                                          (Community Climate System Model version 4)forecast
                                                          model representing an average climate for the 
                                                          first-order second moment uncertainty analysis.
                    Files
                    -----
                    FMP_PVHM_AVG_BMP.fmp:                 MODFLOW-OWHM 2.1.0 farm management process input 
                                                          file for PVHM
                    PVHM_AVG_BMP.nam:                     MODFLOW-OWHM name file for PVHM
                    SFR_Feed_Diversions_Avg_BMP.txt:      diversions time series input for the CCSM4 scenario 
                                                          for the streamflow routing package 
                    SFR_Feed_Inflow_FutureAvg.txt:        inflows time series input for the CCSM4 scenario 
                                                          for the streamflow routing package 
                    PVHM_pest_forecast.pst:               PEST++ control file for uncertainty analysis of 
                                                          PVHM. Note: a single input file is provided. For a 
                                                          forward run set NOPTMAX = 0, and for the first-order
                                                          second moment uncertainty analysis set NOPTMAX = -1.
                    Scripts
                    -------
                    Process_Observation_And_HYDMOD.py:    python file called by Pest_One_Water.bat. This script 
                                                          builds PEST++ instruction and observation file using 
                                                          stream observations and HYDMOD results. 
                    zonebudget_ins_obsv6.py:              python script that uses ZONEBUDGET version 3.01 results to sum seawater
                                                          intrusion from the PVHM model scneario.
                    Pest_One_Water.bat:                   windows batch script to run the forward model.
                    runPest.bat:                          windows batch script to run PEST++ and FOSM uncertainty analysis.
                    
                    Directories
                    -----------
                    arrays
                      PET_CCSM4_RCP85:                    potential evapotranspiration arrays from CCSM4 climate scenario
                      PPT_CCSM4_RCP85:                    precipitation arrays from CCSM4 climate scenario
                    FMP:                     directory that contains inputs to the farm process for PVHM
                          Files
                          -----
                          FRAC_EVAP_IRR_TFR_PVHM_CCSM4_BMP.txt: transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
                          FRAC_TRAN_TFR_PVHM_CCSM4_BMP.txt:     transient file reader input for fraction transpiration per crop input for the farm process (FMP)
                          Kc_CROP_COEF_TFR_PVHM_CCSM4_BMP.txt:  transient file reader input for crop coefficients 
                          NRD_PVHM_BMP_AVG.txt:                 non-routed deliveries input for the farm process package
                          PET_TFR.txt:                          transient file reader input for scale factors for potential evapotranspiration arrays
                          PPT_TFR.txt:                          transient file reader input for scale factors for precipitation arrays
                          EFFECIENCY_TFR_PVHM_CCSM4_BMP.txt:    transient file reader input for irrigation efficiency scale factors for the CNRM climate scenario
                    
                    output:                  directory that contains transient state model output
                          Files
                          -----
                          FB_DETAILS.OUT:                 farm management process farm budget details output file 
                                                          for PVHM
                          FDS.OUT:                        farm management process farm demand supply summary output 
                                                          file for PVHM
                          HOB.out:                        head observation output file from PVHM
                          pvhm_hyd.sav:                   binary HYDMOD observation output file 
                          PVHM_hyd.sth:                   HYDMOD output file for stream stage
                          PVHM_hyd.otf:                   HYDMOD output file for streamflow out of reach
                          PVHM_hyd.inf:                   HYDMOD output file for streamflow into reach  
                          PVHM_hyd.gwh:                   HYDMOD output file for hydrologic head
                          cbcf.cbc:                       MODFLOW-OWHM binary cell budget output file for PVHM
                          PVHM.head:                      MODFLOW-OWHM binary head array output file for PVHM
                          PVHM_list.txt:                  MODFLOW-OWHM list file output for PVHM 
                          o_strm.txt                      MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
                          CCSM4ZonebudgetSWI.out.2.csv    ZONEBUDGET version 3.01 output for scenario CNRM
                          CCSM4ZonebudgetSWI.out.log      ZONEBUDGET version 3.01 log for scenario CNRM
                          storNet_forecast.sim            seawater intrusion forecast calculations
                          Subbasins_juris_SWI.in          Zonebudget file for ZONEBUDGET version 3.01
                          cmd_output.txt:                 MODFLOW-OWHM PVHMH command file
                          Hydfmt.in:                      HYDMOD input file
                          Dates_SP.csv:                   CSV that converts stress period to dates for zonebudget_ins_obsv6.py
                          SFR_OBS.sim:                    simulated and observed values for the streamflow network
                      
                    saved_pestpp_output:      directory that contains the PEST++ control file and output
                                              from the PEST++ run using runPest.bat.
                          Files
                          -----
                          PVHM_pest_forecast.iobj      PEST++ observation value file by iteration
                          PVHM_pest_forecast.ipar      PEST++ parameter value file by iteration
                          PVHM_pest_forecast.isen      PEST++ sensitivity value file by iteration
                          PVHM_pest_forecast.pfm       PEST++ output performance logger
                          PVHM_pest_forecast.pst       PEST++ control file for calibration and uncertainty analysis of 
                                                       PVHM. Note: a single input file is provided. For calibration set 
                                                       NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                       FOSM uncertainty analysis set NOPTMAX = -1.
                          PVHM_pest_forecast.rec       PEST++ output record file
                          PVHM_pest_forecast.rnj       PEST++ binary file for temporary storage of "raw" run results
                          PVHM_pest_forecast.rns       PEST++ binary file for temporary storage of "raw" run results
                          PVHM_pest_forecast.rst       PEST++ binary file containing restart information
                          PVHM_pest_forecast.sen       PEST++ output sensitivity value file
                          PVHM_pest_forecast.svd       PEST++ single value decomposition output file
                          PVHM_pest_forecast.upg.csv   PEST++ output parameter uncertainty file 

                    saved_pestpp_output/SAVE: directory that contains a saved copy of the final PEST++
                                              uncertainty analysis for the PVHM model
                          Files
                          -----
                          PVHM_pest_forecast.fosm_reweight.rei: PEST++ residuals file
                          PVHM_pest_forecast.iobj               PEST++ observation value file by iteration
                          PVHM_pest_forecast.ipar               PEST++ parameter value file by iteration
                          PVHM_pest_forecast.isen               PEST++ sensitivity value file by iteration
                          PVHM_pest_forecast.jcb                PEST++ Jacobian output file
                          PVHM_pest_forecast.par                PEST++ output parameter value file
                          PVHM_pest_forecast.par.usum.csv       PEST++ output FOSM parameter uncertainty file 
                          PVHM_pest_forecast.parb               PEST++ output base parameter vale file for svd
                          PVHM_pest_forecast.pfm                PEST++ output performance logger
                          PVHM_pest_forecast.post.cov           PEST++ posterior covariance matrix
                          PVHM_pest_forecast.pred.usum.csv      PEST++ output FOSM forecast uncertainty file 
                          PVHM_pest_forecast.pst                PEST++ control file for calibration and uncertainty analysis of 
                                                                PVHM. Note: a single input file is provided. For calibration set 
                                                                NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                                FOSM uncertainty analysis set NOPTMAX = -1.
                          PVHM_pest_forecast.rec                PEST++ output record file
                          PVHM_pest_forecast.rei                PEST++ residuals file
                          PVHM_pest_forecast.rid                PEST++ parameter-to-run id mapping
                          PVHM_pest_forecast.rmr                PEST++ log
                          PVHM_pest_forecast.rnj                PEST++ binary file for temporary storage of "raw" run results
                          PVHM_pest_forecast.rns                PEST++ binary file for temporary storage of "raw" run results
                          PVHM_pest_forecast.rst                PEST++ binary file containing restart information
                          PVHM_pest_forecast.sen                PEST++ output sensitivity value file
                          PVHM_pest_forecast.svd                PEST++ single value decomposition output file
                          PVHM_pest_forecast.upg.csv            PEST++ output parameter uncertainty file

                    templates:                directory that contains PEST++ template and instruction files for 
                                              the PVHM CCSM4 forecast uncertainty analysis.
                           Files
                           ----- 
                           EFFECIENCY_TFR_PVHM_CCSM4_BMP.tpl    PEST++ template file for the transient file reader input for irrigation efficiency scale factors
                           Kc_CROP_COEF_TFR_PVHM_CCSM4_BMP.tpl  PEST++ template file for the transient file reader input for crop coeffiecients
                           storNet_forecast.ins                 PEST++ instruction file for seawater intrusion forecast calculations

            model.CNRMforecast:              this directory contains input files for the CNRM (Centre national de recherches météorologiques)
                                             forecast model representing a cooler/wetter climate  for the first-order second moment uncertainty analysis.
                    Files
                    -----
                    FMP_PVHM_WET_BMP.fmp:                 MODFLOW-OWHM 2.1.0 farm management process input 
                                                          file for PVHM
                    PVHM_WET_BMP.nam:                     MODFLOW-OWHM name file for PVHM
                    SFR_Feed_Diversions_Wet_BMP.txt:      diversions time series input for the CNRM scenario 
                                                          for the streamflow routing package 
                    SFR_Feed_Inflow_Wet_BMP.txt:          inflows time series input for the CNRM scenario 
                                                          for the streamflow routing package 
                    PVHM_pest_forecast.pst:               PEST++ control file for uncertainty analysis of 
                                                          PVHM. Note: a single input file is provided. For a 
                                                          forward run set NOPTMAX = 0, and for the first-order
                                                          second moment uncertainty analysis set NOPTMAX = -1.
                    
                    
                    Scripts
                    -------
                    Process_Observation_And_HYDMOD.py:    python file called by Pest_One_Water.bat. This script 
                                                          builds PEST++ instruction and observation file using 
                                                          stream observations and HYDMOD results. 
                    zonebudget_ins_obsv6.py:              python script that uses ZONEBUDGET version 3.01 results to sum seawater
                                                          intrusion from the PVHM model scneario.
                    Pest_One_Water.bat:                   windows batch script to run the forward model.
                    runPest.bat:                          windows batch script to run PEST++ and FOSM uncertainty analysis.
                    
                    Directories
                    -----------
                    arrays:                  directory that contains external array inputs to the PVHM
                      PET_CNRM_RCP85:                     potential evapotranspiration arrays from CNRM climate scenario
                      PPT_CNRM_RCP85:                     precipitation arrays from CNRM climate scenario
                    FMP:                     directory that contains inputs to the farm process for PVHM
                      Files
                      -----
                      FRAC_EVAP_IRR_TFR_PVHM_CNRM_BMP.txt: transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
                      FRAC_TRAN_TFR_PVHM_CNRM_BMP.txt:     transient file reader input for fraction transpiration per crop input for the farm process (FMP)
                      Kc_CROP_COEF_TFR_PVHM_CNRM_BMP.txt:  transient file reader input for crop coeffiecients 
                      NRD_PVHM_BMP_Wet.txt:                non-routed deliveries input for the farm process package
                      PET_TFR.txt:                         transient file reader input for scale factors for potential evapotranspiration arrays
                      PPT_TFR.txt:                         transient file reader input for scale factors for precipitation arrays
                      EFFECIENCY_TFR_PVHM_CNRM_BMP.txt:    transient file reader input for irrigation efficiency scale factors for the CNRM climate scenario
                    
                    output:                  directory that contains transient state model output
                      Files
                      -----
                      FB_DETAILS.OUT:                 farm management process farm budget details output file 
                                                      for PVHM
                      FDS.OUT:                        farm management process farm demand supply summary output 
                                                      file for PVHM
                      HOB.out:                        head observation output file from PVHM
                      pvhm_hyd.sav:                   binary HYDMOD observation output file 
                      PVHM_hyd.sth:                   HYDMOD output file for stream stage
                      PVHM_hyd.otf:                   HYDMOD output file for streamflow out of reach
                      PVHM_hyd.inf:                   HYDMOD output file for streamflow into reach  
                      PVHM_hyd.gwh:                   HYDMOD output file for hydrologic head
                      cbcf.cbc:                       MODFLOW-OWHM binary cell budget output file for PVHM
                      PVHM.head:                      MODFLOW-OWHM binary head array output file for PVHM
                      PVHM_list.txt:                  MODFLOW-OWHM list file output for PVHM 
                      o_strm.txt                      MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
                      CNRMZoneBudgetSWI.out.2.csv     ZONEBUDGET version 3.01 output for scenario CNRM
                      CNRMZoneBudgetSWI.out.log       ZONEBUDGET version 3.01 log for scenario CNRM
                      storNet_forecast.sim            seawater intrusion forecast calculations
                      Subbasins_juris_SWI.in          zone budget file for ZONEBUDGET version 3.01
                      Hydfmt.in:                      HYDMOD input file
                      
                    saved_pestpp_output:      directory that contains the PEST++ control file and output
                                              from the PEST++ run using runPest.bat.
                      Files
                      -----
                      PVHM_pest_forecast.iobj      PEST++ observation value file by iteration
                      PVHM_pest_forecast.ipar      PEST++ parameter value file by iteration
                      PVHM_pest_forecast.isen      PEST++ sensitivity value file by iteration
                      PVHM_pest_forecast.parb      PEST++ output base parameter vale file for svd
                      PVHM_pest_forecast.pfm       PEST++ output performance logger
                      PVHM_pest_forecast.pst       PEST++ control file for calibration and uncertainty analysis of 
                                                   PVHM. Note: a single input file is provided. For calibration set 
                                                   NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                   FOSM uncertainty analysis set NOPTMAX = -1.
                      PVHM_pest_forecast.rec       PEST++ output record file
                      PVHM_pest_forecast.rid       PEST++ parameter-to-run id mapping	
                      PVHM_pest_forecast.rnj       PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rns       PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rst       PEST++ binary file containing restart information
                      PVHM_pest_forecast.sen       PEST++ output sensitivity value file
                      PVHM_pest_forecast.svd       PEST++ single value decomposition output file
                      PVHM_pest_forecast.upg.csv   PEST++ output parameter uncertainty file 

                    saved_pestpp_output/SAVE: directory that contains a saved copy of the final PEST++
                                              uncertainty analysis for the PVHM model
                      Files
                      -----
                      PVHM_pest_forecast.fosm_reweight.rei: PEST++ residuals file
                      PVHM_pest_forecast.iobj               PEST++ observation value file by iteration
                      PVHM_pest_forecast.ipar               PEST++ parameter value file by iteration
                      PVHM_pest_forecast.isen               PEST++ sensitivity value file by iteration
                      PVHM_pest_forecast.jcb                PEST++ Jacobian output file
                      PVHM_pest_forecast.par                PEST++ output parameter value file
                      PVHM_pest_forecast.par.usum.csv       PEST++ output FOSM parameter uncertainty file 
                      PVHM_pest_forecast.parb               PEST++ output base parameter vale file for svd
                      PVHM_pest_forecast.pfm                PEST++ output performance logger
                      PVHM_pest_forecast.post.cov           PEST++ posterior covariance matrix
                      PVHM_pest_forecast.pred.usum.csv      PEST++ output FOSM forcast uncertainty file 
                      PVHM_pest_forecast.pst                PEST++ control file for calibration and uncertainty analysis of 
                                                            PVHM. Note: a single input file is provided. For calibration set 
                                                            NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                            FOSM uncertainty analysis set NOPTMAX = -1.
                      PVHM_pest_forecast.rec                PEST++ output record file
                      PVHM_pest_forecast.rei                PEST++ residuals file
                      PVHM_pest_forecast.rid                PEST++ parameter-to-run id mapping
                      PVHM_pest_forecast.rmr                PEST++ log
                      PVHM_pest_forecast.rnj                PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rns                PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rst                PEST++ binary file containing restart information
                      PVHM_pest_forecast.sen                PEST++ output sensitivity value file
                      PVHM_pest_forecast.svd                PEST++ single value decomposition output file
                      PVHM_pest_forecast.upg.csv            PEST++ output parameter uncertainty file

                    templates:                directory that contains PEST++ template and instruction files for 
                                              the PVHM CNRM forecast uncertainty analysis.
                      Files
                      ----- 
                      EFFECIENCY_TFR_PVHM_CNRM_BMP.tpl     PEST++ template file for the transient file reader input for irrigation efficiency scale factors
                      Kc_CROP_COEF_TFR_PVHM_CNRM_BMP.tpl   PEST++ template file for the transient file reader input for crop coeffiecients
                      storNet_forecast.ins                 PEST++ instruction file for seawater intrusion forecast calculations

            model.MIROCforecast:          this directory contains input files for the MIROC (Model for Interdisciplinary Research on Climate Earth System Model)
                                          forecast model representing a drier and warmer climate  for the first-order second moment uncertainty analysis.
                    Files
                    -----
                    PVHM_pest_forecast.pst                  PEST++ control file for calibration and uncertainty analysis of 
                                                            PVHM. Note: a single input file is provided. For calibration set 
                                                            NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                            FOSM uncertainty analysis set NOPTMAX = -1.
                    FMP_PVHM_DRY_BMP.fmp:                   MODFLOW-OWHM 2.1.0 farm management process input 
                                                            file for PVHM
                    PVHM_DRY_BMP.nam:                       MODFLOW-OWHM name file for PVHM
                    SFR_Feed_Diversions_Dry_BMP.txt:        diversions time series input for the MIROC scenario 
                                                            for the streamflow routing package 
                    SFR_Feed_Inflow_Dry_BMP.txt:            inflows time series input for the MIROC scenario 
                                                            for the streamflow routing package 

                    Scripts                                 
                    -------                                 
                    Process_Observation_And_HYDMOD.py:      python file called by Pest_One_Water.bat. This script 
                                                            builds PEST++ instruction and observation file using 
                                                            stream observations and HYDMOD results. 
                    zonebudget_ins_obsv6.py:                python script that uses ZONEBUDGET version 3.01 results to sum seawater
                                                            intrusion from the PVHM model scneario.
                    Pest_One_Water.bat:                     windows batch script to run the forward model.
                    runPest.bat:                            windows batch script to run PEST++ and FOSM uncertainty analysis.

                    Directories                             
                    -----------                             
                    arrays:                                 directory that contains external array inputs to the PVHM
                      PET_MIROC_RCP85:                      potential evapotranspiration arrays from MIROC climate scenario
                      PPT_MIROC_RCP85:                      precipitation arrays from MIROC climate scenario
                    FMP:                                    directory that contains inputs to the farm process for PVHM
                      Files
                      -----
                      FRAC_EVAP_IRR_TFR_PVHM_MIROC_BMP.txt: transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
                      FRAC_TRAN_TFR_PVHM_MIROC_BMP.txt:     transient file reader input for fraction transpiration per crop input for the farm process (FMP)
                      Kc_CROP_COEF_TFR_PVHM_MIROC_BMP.txt:  transient file reader input for crop coeffiecients 
                      NRD_PVHM_BMP_Dry.txt:                 non-routed deliveries input for the farm process package
                      PET_TFR.txt:                          transient file reader input for scale factors for potential evapotranspiration arrays
                      PPT_TFR.txt:                          transient file reader input for scale factors for precipitation arrays
                      EFFECIENCY_TFR_PVHM_MIROC_BMP.txt:    transient file reader input for irrigation efficiency scale factors for the MIROC climate scenario
                    
                    output:                  directory that contains transient state model output
                      Files
                      -----
                      FB_DETAILS.OUT:                 farm management process farm budget details output file 
                                                      for PVHM
                      FDS.OUT:                        farm management process farm demand supply summary output 
                                                      file for PVHM
                      HOB.out:                        head observation output file from PVHM
                      pvhm_hyd.sav:                   binary HYDMOD observation output file 
                      PVHM_hyd.sth:                   HYDMOD output file for stream stage
                      PVHM_hyd.otf:                   HYDMOD output file for streamflow out of reach
                      PVHM_hyd.inf:                   HYDMOD output file for streamflow into reach  
                      PVHM_hyd.gwh:                   HYDMOD output file for hydrologic head
                      cbcf.cbc:                       MODFLOW-OWHM binary cell budget output file for PVHM
                      PVHM.head:                      MODFLOW-OWHM binary head array output file for PVHM
                      PVHM_list.txt:                  MODFLOW-OWHM list file output for PVHM 
                      o_strm.txt                      MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
                      MIROCZoneBudgetSWI.out.2.csv    ZONEBUDGET version 3.01 output for scenario CNRM
                      MIROCZoneBudgetSWI.out.log      ZONEBUDGET version 3.01 log for scenario CNRM
                      storNet_forecast.sim            seawater intrusion forecast calculations
                      Subbasins_juris_SWI.in          zone budget file for ZONEBUDGET version 3.01
                      
                    saved_pestpp_output:      directory that contains the PEST++ control file and output
                                              from the PEST++ run using runPest.bat.
                      Files
                      -----
                      PVHM_pest_forecast.iobj        PEST++ observation value file by iteration
                      PVHM_pest_forecast.ipar        PEST++ parameter value file by iteration
                      PVHM_pest_forecast.isen        PEST++ sensitivity value file by iteration
                      PVHM_pest_forecast.parb        PEST++ output base parameter vale file for svd
                      PVHM_pest_forecast.pfm         PEST++ output performance logger
                      PVHM_pest_forecast.pst         PEST++ control file for calibration and uncertainty analysis of 
                                                     PVHM. Note: a single input file is provided. For calibration set 
                                                     NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                     FOSM uncertainty analysis set NOPTMAX = -1.
                      PVHM_pest_forecast.rec         PEST++ output record file
                      PVHM_pest_forecast.rid         PEST++ parameter-to-run id mapping	
                      PVHM_pest_forecast.rnj         PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rns         PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rst         PEST++ binary file containing restart information
                      PVHM_pest_forecast.sen         PEST++ output sensitivity value file
                      PVHM_pest_forecast.svd         PEST++ single value decomposition output file
                      PVHM_pest_forecast.upg.csv     PEST++ output parameter uncertainty file 

                    saved_pestpp_output/SAVE: directory that contains a saved copy of the final PEST++
                                              uncertainty analysis for the PVHM model
                      Files
                      -----
                      PVHM_pest_forecast.fosm_reweight.rei: PEST++ residuals file
                      PVHM_pest_forecast.iobj               PEST++ observation value file by iteration
                      PVHM_pest_forecast.ipar               PEST++ parameter value file by iteration
                      PVHM_pest_forecast.isen               PEST++ sensitivity value file by iteration
                      PVHM_pest_forecast.jcb                PEST++ Jacobian output file
                      PVHM_pest_forecast.par                PEST++ output parameter value file
                      PVHM_pest_forecast.par.usum.csv       PEST++ output FOSM parameter uncertainty file 
                      PVHM_pest_forecast.parb               PEST++ output base parameter vale file for svd
                      PVHM_pest_forecast.pfm                PEST++ output performance logger
                      PVHM_pest_forecast.post.cov           PEST++ posterior covariance matrix
                      PVHM_pest_forecast.pred.usum.csv      PEST++ output FOSM forcast uncertainty file 
                      PVHM_pest_forecast.pst                PEST++ control file for calibration and uncertainty analysis of 
                                                            PVHM. Note: a single input file is provided. For calibration set 
                                                            NOPTMAX > 0, for a forward run set NOPTMAX = 0, and for 
                                                            FOSM uncertainty analysis set NOPTMAX = -1.
                      PVHM_pest_forecast.rec                PEST++ output record file
                      PVHM_pest_forecast.rei                PEST++ residuals file
                      PVHM_pest_forecast.rid                PEST++ parameter-to-run id mapping
                      PVHM_pest_forecast.rmr                PEST++ log
                      PVHM_pest_forecast.rnj                PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rns                PEST++ binary file for temporary storage of "raw" run results
                      PVHM_pest_forecast.rst                PEST++ binary file containing restart information
                      PVHM_pest_forecast.sen                PEST++ output sensitivity value file
                      PVHM_pest_forecast.svd                PEST++ single value decomposition output file
                      PVHM_pest_forecast.upg.csv            PEST++ output parameter uncertainty file

                    templates:                directory that contains PEST++ template and instruction files for 
                                              the PVHM CNRM forecast uncertainty analysis.
                      Files
                      ----- 
                      EFFECIENCY_TFR_PVHM_MIROC_BMP.tpl    PEST++ template file for the transient file reader input for irrigation efficiency scale factors
                      Kc_CROP_COEF_TFR_PVHM_MIROC_BMP.tpl  PEST++ template file for the transient file reader input for crop coeffiecients
                      storNet_forecast.ins                 PEST++ instruction file for seawater intrusion forecast calculations
                      
           .\python\:                     This directory contains optional scripts that perform postprocessing 
                                          model results and generating figures used in the publication. Scripts within 
                                          this directory were developed using Python 3.9 but works with 3.7-3.9.  The 
                                          scripts can be run in the batch script by setting the python path to their 
                                          local python installation path. These are provided as a convenience
                                          and are not necessary to the operation of the model. Post-processing can 
                                          be preformed using standard MODFLOW or user-preferred post-processing utilities.
                     Directories
                     -----------
                     Dataworth:                contains datawoth plots
                     HOB_HydrographPlots:      contains hydrograph plots
                     PanelPlots:               contains panel plots 
                     Boxplots:                 contains boxplots 
					 ForecastResults:          contains the results of the FOSM uncertainty analysis
                         Subdirectories:       contains FOSM output for each forecast divided into climate scenario. All groundwater level 
                                               forecasts were moved to the GWEForecasts folder, and all seawater intrusion forecasts were
                                               moved to the SWIForecasts folder for analysis. Each csv starts with the climate scenario
                                               name, followed by the forecast name, followed by "FR" for forecast. The files were created from
											   the PVHM_pest_forecast.pred.usum.csv file that is the output from the FOSM uncertainty analysis.
                         CCSM4:                all forecast results from the average climate scenario (CCSM4)
                         CRNM:                 all forecast results from the wet climate scenario (CRNM)
                         MIROC:                all forecast results from the dry climate scenario (MIROC)
                         GWEForecasts:         all groundwater level forecast results from all climate scenarios
                         SWIForecasts:         all seawater intrusion forecast results from all climate scenarios
                         statistics:           breakdown of statistics from the FOSM runs across all climatess
                         
                     Scripts
                     -------
                     post-processing.bat:               batch file to run python scripts to post-process
                                                        output for journal article
                     PlotHOB_Hydrographs.py:            script that plots well hydrographs for historical
                                                        model run and the three climate scenarios from 
                                                        the HOB.out and pvhm_hyd.sav HYDMOD file
                     hobs_output.py:                    module that is included to provide a driver for 
                                                        reading Head observation (HOB) package output. The 
                                                        user should not call this module directly.
                     HYDMOD_output.py:                  module that is included to provide a driver for 
                                                        reading HYDMOD (HYD) package binary output. The 
                     PanelPlotNew:                      script that processes the FOSM results into 
                                                        timeseries panel plots
                     PlotDataWorth.py:                  script uses a pyemu dataworth method to get a 
                                                        dataframe the prior and posterior uncertainty
                                                        reduction as a result of some parameter becoming 
                                                        perfectly known
                     ProcessAndPlotForecasts.py:        script that processes PVHM_pest_forecast.pred.usum.csv
                                                        and sorts the by forecast scenario in the
                                                        ./ForecastResults folder and plots the box and 
                                                        whiskers plots and statistics
                     Files                              
                     -----                              
                     metric_labels.csv                  file with metrics for each analysis used in the
                                                        ProcessAndPlotForecasts.py script
					 
        .\GIS\:                        Data in this directory includes the shapefiles:
                          
                Model grid - PVHM_Grid.shp 
                   - cell number, row, column, active model ID: 0=inactive, 1=onshore, 2=offshore, Farm ID (water balance subregions) 
                
                Stream Network - Stream_Network.shp
                   - row, column, segment, reach
                   
                Inflow Locations - Stream_Inflows.shp
                   -Inflow ID, segment 
                
                Diversion Locations - Diversion_Locations.shp
                   - Name of Diverion
                
                Location of wells used for calibration to water levels - Calibration_Wells.shp
                   -Well Name
                   
                General Head Boundary Wells - GHBwells2022.shp
                   Name of well
                   
                Wells used in forecast uncertainty - Forecast_Wells.shp
                   Name of forecast well
        
    4. \bin\:             Contains all the executable files used to run the 
                          MODFLOW-OWHM and PEST++ simulations
        Directories
        -----------
        python:                      folder containing python 2.7 library and executable
        
            Files
            -----------
            ipestpp-glm.exe:        This directory contains a copy of the PEST++ version 
                                    5.0 source code (White and others, 2020; 
                                    https://doi.org/10.3133/tm7C26).
            zonbud3.exe:            ZONEBUDGET version 3.01 executable
            HYDFMT17.exe            HYDMOD executable
            MODFLOW-OWHM.exe:       Boyce, S.E., 2024, MODFLOW One-Water Hydrologic Flow Model (MODFLOW-OWHM)
                                    Conjunctive Use and Integrated Hydrologic Flow Modeling Software,
                                    version 2.3.0: U.S. Geological Survey Software Release, https://doi.org/10.5066/P9P8I8GS
    
    5. \georef\:          Contains a shapefile defining the active and 
                          inactive model areas.
                                
        PVHM2024.shp:    GIS file containing the active offshore and onshore
                         and inactive extent of the PVHM. 0 - Inactive Grid;
                         1, 2 - Active onshore grid, active offshore grid
                          
    6. \model\:          Contains all the input files for the MODFLOW-OWHM
                         simulations documented in the journal article.
                         
        Directories
        -----------
        externalfiles:                this directory contains shared input files that all PVHM
                                      model scenarios 
            Files
            -----
            Allu_cl_pc_lay2.txt:         texture array for the multiplier package  
            Allu_pc_lay1.txt:            texture array for the multiplier package
            ar_cl_pc_lay4.txt:           texture array for the multiplier package
            ar_low_pc_lay5.txt:          texture array for the multiplier package
            ar_up_pc_lay3.txt:           texture array for the multiplier package
            CROP_NAMES.txt:              names of crops for the farm process pacakge
            DrnCells_AllReturnFlow.drt:  MODFLOW-OWHM drain package input file         
            FARM_WELLS.txt:              farm supply wells for the demand-driven farm process
            lay1newabc_CF_zone.txt:      texture array for the multiplier package
            lay1newabc_UC_zone.txt:      texture array for the multiplier package
            lay2_top_al_cl.txt:          Discretization (DIS) package TOP input for layer 2
            lay3new_CF_zone.txt:         texture array for the multiplier package
            lay3new_UC_zone.txt:         texture array for the multiplier package
            lay3_up_ar_top.txt:          Discretization (DIS) package TOP input for layer 3
            lay4_up_ar_cl_top.txt:       Discretization (DIS) package TOP input for layer 4
            lay5_lo_ar_top.txt:          Discretization (DIS) package TOP input for layer 5
            lay6new_CF_zone.txt:         texture array for the multiplier package
            lay6new_UC_zone.txt:         texture array for the multiplier package
            lay6_base.txt:               Discretization (DIS) package BOTM input for layer 6
            lay6_top.txt:                Discretization (DIS) package TOP input for layer 6
            LU2011_CDS.txt:              land use array for year 2011
            LU2012_CDS.txt:              land use array for year 2012
            LU2013_CDS.txt:              land use array for year 2013
            LU2014_CDS.txt:              land use array for year 2014
            LU2015_CDS.txt:              land use array for year 2015
            LU2016_CDS.txt:              land use array for year 2016
            LU2017_CDS.txt:              land use array for year 2017
            LU2018_CDS.txt:              land use array for year 2018
            LU2019.txt:                  land use array for year 2019
            LU2020.txt:                  land use array for year 2020
            LU2021.txt:                  land use array for year 2021
            LU2022.txt:                  land use array for year 2022
            lu_1970c.txt:                land use array for year 1970
            lu_1989.txt:                 land use array for year 1989
            lu_1991.txt:                 land use array for year 1991
            lu_1993a.txt:                land use array for year 1993
            lu_1997.txt:                 land use array for year 1997
            lu_2000.txt:                 land use array for year 2000
            lu_2006.txt:                 land use array for year 2006
            lu_2006_cds.txt:             land use array for year 2006 with CDS
            lu_2009_cds.txt:             land use array for year 2009 with CDS
            MNW2_Updated.mnw2:           MODFLOW-OWHM multi-node well 2 package input file
            PCG2.txt:                    MODFLOW-OWHM PCG package solver input file
            pur_pc_lay6.txt:             texture array for the multiplier package
            PVHM.lpf:                    MODFLOW-OWHM layer property flow package input file
            PVHM_HYDMOD.hyd              MODFLOW-OWHM HYDMOD package input file
            PVHM_MULT.txt                MODFLOW-OWHM multiplier package input file
            PVHM_N1.zon                  MODFLOW-OWHM zone package input file
            PVHM_sfr_BCM_Feed.sfr        MODFLOW-OWHM streamflow-routing package input file
            PVHM_subbasins_byAq_SWI.zon: zone file for processing zone budget
            pvmf2k_hfm_top.txt:          Discretization (DIS) package BOTM input for layer 1
            surrgo_soils_FMP.txt:        soil type array input for FMP
            Zayante_all_LY6.hfb:         MODFLOW-OWHM HFB6 - Horizontal Flow Barrier Package input file
            zone_lay1abc.txt:            zone array for the MODFLOW-OWHM zone file
            zone_lay1b.txt:              Basic (BAS) package IBOUND input for layer 1
            zone_lay2ab.txt:             Basic (BAS) package IBOUND input for layer 2 & zone array for the MODFLOW-OWHM zone file
            zone_lay3a.txt:              Basic (BAS) package IBOUND input for layer 3
            zone_lay3a_ADJC.txt:         zone array for the MODFLOW-OWHM zone file
            zone_lay4b.txt:              Basic (BAS) package IBOUND input for layer 4 & zone array for the MODFLOW-OWHM zone file
            zone_lay5a.txt:              Basic (BAS) package IBOUND input for layer 5
            zone_lay5ab.txt:             zone array for the MODFLOW-OWHM zone file
            zone_lay6a.txt:              Basic (BAS) package IBOUND input for layer 6 & zone array for the MODFLOW-OWHM zone file

        externalclimateforecastfiles: this directory contains shared input files that all 
                                      climate forecast models use
            Files
            -----
            ADDED_DEMAND_OFF.txt:              added demand to simulate ASR infiltration basin 
            ADDED_DEMAND_ON_Hark.txt:          added demand to simulate ASR infiltration basin 
            ADDED_DEMAND_ON_HarkWat.txt:       added demand to simulate ASR infiltration basin 
            ADDED_DEMAND_TFR.txt:              transient file reader input file for added demand to simulate ASR infiltration basin   
            BMP_SRD_TFR_NEW.txt:               transient file reader input file for semi-routed deliveries 
            Dates_SP.csv:                      conversion from dates to stress periods for zone budget script
            Domestic_wells_Future.wel:         MODFLOW-OWHM well package input file
            Domestic_Well_Pumpage.txt:         domestic well pumpage input for the well package
            DrnCells_All.drt:                  MODFLOW-OWHM drain package input file
            FARM_ID_2021.txt:                  array for farm locations
            FEI_PVHM.txt:                      fraction irrigation loss to evaporation input for the farm process (FMP)
            FTR_PVHM.txt:                      fraction transpiration per crop input for the farm process (FMP)
            Future_SLR_GHB50.txt:              future sea level rise for offshore general head boundary from 
                                               CanESM2 50% projection,0 m MSL = 0.904 m NAVD88, Monterrey Station
            GHB233H1.txt:                      groundwater levels from onshore general head boundary well
            GHB333H1.txt:                      groundwater levels from onshore general head boundary well
            GHBCWD10.txt:                      groundwater levels from onshore general head boundary well
            GHBCWD12_6.txt:                    groundwater levels from onshore general head boundary well
            GHBCWD_BLK.txt:                    groundwater levels from onshore general head boundary well
            GHBSCA1A_6.txt:                    groundwater levels from onshore general head boundary well
            GHBSCA1B_5.txt:                    groundwater levels from onshore general head boundary well
            GHBSCA1C_3.txt:                    groundwater levels from onshore general head boundary well
            GHB_12D1.txt:                      groundwater levels from onshore general head boundary well
            GHB_16D1.txt:                      groundwater levels from onshore general head boundary well
            GHB_4L1.txt:                       groundwater levels from onshore general head boundary well
            GHB_CWD3.txt:                      groundwater levels from onshore general head boundary well
            GHB_MWA_1.txt:                     groundwater levels from onshore general head boundary well
            HOB_Forecastv5.txt:                MODFLOW-OWHM head observation package input file                
            IRRIGATION_PVHM_BMP.txt:           irrigation flag input for farm process (FMP) 
            Kc_Crop_Coef_PVHM_BMP.txt:         transient file reader input file for crop coefficient
            MNW2_FWEL_Feed_Future.txt:         farm supply well input for FMP demand driven wells
            MNW2_FWEL_Feed_Idle_Future.txt:    idle well file without pumping for the multi-node well package
            MNW2_MnI_Feed_Future.txt:          municipal well pumpage file for the multi-node well package
            OFE_Blocks_PVHM_BMP.txt:           irrigation efficiency with irrigation flag 
            PVHM.bas:                          MODFLOW-OWHM basic package input file
            PVHM.dis:                          MODFLOW-OWHM discretization package input file
            PVHM.pvl:                          MODFLOW-OWHM parameter value package input file
            PVHM_2013_2100_heads.oc:           MODFLOW-OWHM output control package input file
            PVHM_LU_TFR.txt:                   transient file reader input file for land use 
            S600002L01.txt:                    starting head array for layer 1 in the Basic package
            S600002L02.txt:                    starting head array for layer 2 in the Basic package
            S600002L03.txt:                    starting head array for layer 3 in the Basic package
            S600002L04.txt:                    starting head array for layer 4 in the Basic package
            S600002L05.txt:                    starting head array for layer 5 in the Basic package
            S600002L06.txt:                    starting head array for layer 6 in the Basic package
            semi_route_deliv_cds_new_All.txt:  semi-routed deliveries from SFR segment and reach to farm receiving delivery
            semi_route_deliv_cds_new_Hark.txt: semi-routed deliveries from SFR segment and reach to farm receiving delivery for ASR pond
            semi_route_deliv_noncds_new.txt:   semi-routed deliveries from SFR segment and reach to farm receiving delivery
            WaterBanking_TFR_IXJ.txt:          waterbanking file for represention of MARR

        model.historical:            this directory contains input files for the historical 
                                     PVHM update and extension.
            Directories
            -----------
            arrays
              BCM_PET:                     potential evapotranspiration arrays from basin characterization model (BCM)
              BCM_PPT:                     precipitation arrays from basin characterization model (BCM)
              InitialHeads:                initial heads for hisotrical model from steady state
              PRISM_2km_data:              PRISM arrays for historical climate precipitation
              PVHM_hist_outputs_pet:       PRISM arrays for historical climate evapotranspiration
            input
               Files
               -----
               SW_Loss_Irrig_Frac.txt:          surface water loss fraction from irrigation list input for FMP
               SW_Loss_Precip_Frac.txt:         surface water loss fraction from precipitation list input for FMP
               PVHM_subbasins_byAq_SWI.zon:     zone file for processing zone budget
               Domestic_Well_Pumpage.txt:       domestic well pumpage input for the well package
               GHB_4L1.txt:                     groundwater levels from onshore general head boundary well
               SW_Loss_Precip_Frac.txt:         surface water loss fraction from precipitation list input for FMP
               FEI_PVHM.txt:                    fraction irrigation loss to evaporation input for the farm process (FMP)
               FTR_PVHM.txt:                    fraction transpiration per crop input for the farm process (FMP)
               GHB08D01.txt:                    groundwater levels from onshore general head boundary well
               GHB10K01.txt:                    groundwater levels from onshore general head boundary well
               GHB10Q01.txt:                    groundwater levels from onshore general head boundary well
               GHB33H02.txt:                    groundwater levels from onshore general head boundary well
               GHB_1967_2022.ghb:               MODFLOW-OWHM general head bounday package input file
               GHB_CC51_3.txt:                  groundwater levels from onshore general head boundary well
               Historic_SLR_GHB.txt:            historical sea level rise from Monterrey station
               GHB233H1.txt:                    groundwater levels from onshore general head boundary well
               GHB333H1.txt:                    groundwater levels from onshore general head boundary well
               GHBCWD10.txt:                    groundwater levels from onshore general head boundary well
               GHB_12D1.txt:                    groundwater levels from onshore general head boundary well
               GHB_16D1.txt:                    groundwater levels from onshore general head boundary well
               GHB_CWD3.txt:                    groundwater levels from onshore general head boundary well
               GHB_MWA_1.txt:                   groundwater levels from onshore general head boundary well
               GHBCWD12_6.txt:                  groundwater levels from onshore general head boundary well
               GHBCWD_BLK.txt:                  groundwater levels from onshore general head boundary well
               GHBSCA1A_6.txt:                  groundwater levels from onshore general head boundary well
               GHBSCA1B_5.txt:                  groundwater levels from onshore general head boundary well
               GHBSCA1C_3.txt:                  groundwater levels from onshore general head boundary well
               PVHM_subbasins_byAq_SWI.zon:     zone file for processing zone budget
               PVHM.pvl:                        MODFLOW-OWHM parameter value package input file
               Domestic_wells_TAB.wel:          MODFLOW-OWHM well package input file
               Efficiency_TFR_PVHM.txt:         transient file reader input file for farm efficiency  scale factor
               ET_Ref_TFR.txt:                  transient file reader input file for reference evapotranspiration scale factor
               FARM_ID_2022.txt:                array for farm locations
               FMP_PVHM.fmp:                    MODFLOW-OWHM farm process package input file
               semi_route_deliv_noncds_new.txt: semi-routed deliveries from SFR segment and reach to farm receiving delivery
               HOB_2022.txt:                    MODFLOW-OWHM head observation package input file
               Hydfmt.in:                       file read by HYDMOD to process simulated observations
               IRRIGATION_PVHM_NEW.txt:         irrigation flag input for farm process (FMP) 
               Kc_Crop_Coef_PVHM_NEW.txt:       crop coefficient with irrigation flag for the farm process package
               KC_SFAC_PVHM_63_Present.txt:     transient file reader input file for crop coefficient scale factor
               MNW2_FWEL_Feed.txt:              farm supply well input for FMP demand driven wells
               MNW2_FWEL_Feed_Idle.txt:         idle well file without pumping for the multi-node well package
               MNW2_MnI_Feed.txt:               municipal well pumpage file for the multi-node well package
               NRD_PVHM.txt:                    non-routed deliveries input for the farm process package
               OFE_Blocks_PVHM_NEW.txt:         irrigation efficiency with irrigation flag 
               Precip_TFR.txt:                  transient file reader input file for precipitation scale factor
               PVHM.bas:                        MODFLOW-OWHM basic package input file
               PVHM_2022.dis:                   MODFLOW-OWHM discretization package input file
               PVHM_GAGE.txt:                   MODFLOW-OWHM stream gage package input file
               PVHM_Heads_selectSP.oc:          MODFLOW-OWHM output control package input file
               PVHM_LU_TFR.txt:                 transient file reader input file for land use 
               semi_route_deliv_cds_new.txt:    semi-routed deliveries from SFR segment and reach to farm receiving delivery
               SFR_Diversions_Feed.txt:         timeseries file of diversions for the streamflow-routing package
               SFR_Inflow_Feed.txt:             timeseries file of inflows for the streamflow-routing package
               SRD_TFR_New.txt:                 transient file reader input file for semi-routed delivery
               Subbasins_juris_SWI.in:          zone file for zone budget
               
            Files
            -----
            Run_One_Water.bat             Batch file that runs the model
            PVHM_1963_2022.nam            MODFLOW-OWHM name file 

        model.CCSM4forecast:         this directory contains input files for the 
                                     CCSM4 (Community Climate System Model version 4)
                                     forecast model representing an average climate
            Directories
            -----------
            arrays
              PET_CCSM4_RCP85:           potential evapotranspiration arrays from CCSM4 climate scenario
              PPT_CCSM4_RCP85:           precipitation arrays from CCSM4 climate scenario
            
            Files
            -----
            EFFECIENCY_TFR_PVHM_CCSM4_BMP.txt:    transient file reader input for irrigation efficiency scale factors for
                                                  CCSM4 climate scenario
            FMP_PVHM_AVG_BMP.fmp:                 MODFLOW-OWHM 2.1.0 farm management process input file 
            FRAC_EVAP_IRR_TFR_PVHM_CCSM4_BMP.txt: transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
            FRAC_TRAN_TFR_PVHM_CCSM4_BMP.txt:     transient file reader input for fraction transpiration per crop input for the farm process (FMP)
            GHB_2014_2100_NEW_SWI.txt:            MODFLOW-OWHM general head boundary package input file
            Hydfmt.in:                            file read by HYDMOD to process simulated observations
            Kc_CROP_COEF_TFR_PVHM_CCSM4_BMP.txt:  transient file reader input for crop coeffiecients
            NRD_PVHM_BMP_AVG.txt:                 non-routed deliveries input for the farm process package
            PET_TFR.txt:                          transient file reader input for scale factors for potential evapotranspiration arrays
            PPT_TFR.txt:                          transient file reader input for scale factors for precipitation arrays
            PVHM_AVG_BMP.nam:                     MODFLOW-OWHM name file 
            Run_One_Water.bat:                    Batch file that runs the model
            SFR_Feed_Diversions_Avg_BMP.txt:      timeseries file of diversions for the streamflow-routing package
            SFR_Feed_Inflow_FutureAvg.txt:        timeseries file of inflows for the streamflow-routing package
            Subbasins_juris_SWI.in:               zone file for zone budget
       
        model.CNRMforecast:          this directory contains input files for the 
                                     CNRM (Centre national de recherches météorologiques)
                                     forecast model representing a cooler/wetter climate 
            Directories
            -----------
            arrays
              PET_CNRM_RCP85:           potential evapotranspiration arrays from CNRM climate scenario
              PPT_CNRM_RCP85:           precipitation arrays from CNRM climate scenario
            
            Files
            -----
            EFFECIENCY_TFR_PVHM_CNRM_BMP.txt:     transient file reader input for irrigation efficiency scale factors for
                                                  CNRM climate scenario
            FMP_PVHM_WET_BMP.fmp:                 MODFLOW-OWHM 2.1.0 farm management process input file 
            FRAC_EVAP_IRR_TFR_PVHM_CNRM_BMP.txt:  transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
            FRAC_TRAN_TFR_PVHM_CNRM_BMP.txt:      transient file reader input for fraction transpiration per crop input for the farm process (FMP)
            GHB_2014_2100_NEW_SWI.txt:            MODFLOW-OWHM general head boundary package input file
            Hydfmt.in:                            file read by HYDMOD to process simulated observations
            Kc_CROP_COEF_TFR_PVHM_CNRM_BMP.txt:   transient file reader input for crop coeffiecients
            NRD_PVHM_BMP_Wet.txt:                 non-routed deliveries input for the farm process package
            PET_TFR.txt:                          transient file reader input for scale factors for potential evapotranspiration arrays
            PPT_TFR.txt:                          transient file reader input for scale factors for precipitation arrays
            PVHM_WET_BMP.nam:                     MODFLOW-OWHM name file 
            Run_One_Water.bat:                    Batch file that runs the model
            SFR_Feed_Diversions_Wet_BMP.txt:      timeseries file of diversions for the streamflow-routing package
            SFR_Feed_Inflow_Wet_BMP.txt           timeseries file of inflows for the streamflow-routing package
            Subbasins_juris_SWI.in:               zone file for zone budget

        model.MIROCforecast:         this directory contains input files for the 
                                     MIROC (Model for Interdisciplinary Research on Climate Earth System Model)
                                     forecast model representing a drier and warmer climate
            Directories
            -----------
            arrays
              PET_MIROC_RCP85:           potential evapotranspiration arrays from MIROC climate scenario
              PPT_MIROC_RCP85:           precipitation arrays from MIROC climate scenario
            
            Files
            -----
            EFFECIENCY_TFR_PVHM_MIROC_BMP.txt:    transient file reader input for irrigation efficiency scale factors for
                                                  MIROC climate scenario
            FMP_PVHM_DRY_BMP.fmp:                 MODFLOW-OWHM 2.1.0 farm management process input file 
            FRAC_EVAP_IRR_TFR_PVHM_MIROC_BMP.txt: transient file reader input for fraction irrigation loss to evaporation input for the farm process (FMP)
            FRAC_TRAN_TFR_PVHM_MIROC_BMP.txt:     transient file reader input for fraction transpiration per crop input for the farm process (FMP)
            GHB_2014_2100_NEW_SWI.txt:            MODFLOW-OWHM general head boundary package input file
            Hydfmt.in:                            file read by HYDMOD to process simulated observations
            Kc_CROP_COEF_TFR_PVHM_MIROC_BMP.txt:  transient file reader input for crop coeffiecients 
            NRD_PVHM_BMP_Dry.txt:                 non-routed deliveries input for the farm process package
            PET_TFR.txt:                          transient file reader input for scale factors for potential evapotranspiration arrays
            PPT_TFR.txt:                          transient file reader input for scale factors for precipitation arrays
            PVHM_DRY_BMP.nam:                     MODFLOW-OWHM name file 
            Run_One_Water.bat:                    Batch file that runs the model
            SFR_Feed_Diversions_Dry_BMP.txt:      timeseries file of diversions for the streamflow-routing package
            SFR_Feed_Inflow_Dry_BMP.txt           timeseries file of inflows for the streamflow-routing package
            Subbasins_juris_SWI.in:               zone file for zZONEBUDGET version 3.01

    E. \output\:                     Contains model output for the historical PVHM and 
                                     three future climate scenarios documented in this 
                                     data release.
                          
        1. .\outputhistorical        Contains output for the historical model
                              
            Files
            -----
            HistorialZoneBudgetSWI.out.2.csv: ZONEBUDGET version 3.01 output for PVHM
            HistorialZoneBudgetSWI.out.log:   ZONEBUDGET version 3.01 log for PVHM
            o_strm.txt                        MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
            FB_DETAILS.OUT:                   farm management process farm budget details output file 
                                              for PVHM
            FDS.OUT:                          farm management process farm demand supply summary output 
                                              file for PVHM
            pvhm_hyd.sav:                     binary HYDMOD observation output file 
            PVHM_hyd.sth:                     HYDMOD output file for stream stage
            PVHM_hyd.otf:                     HYDMOD output file for streamflow out of reach
            PVHM_hyd.inf:                     HYDMOD output file for streamflow into reach  
            PVHM_hyd.gwh:                     HYDMOD output file for hydrologic head
            HOB.out:                          head observation output file from PVHM
            cbcf.out:                         MODFLOW-OWHM binary cell budget output file for PVHM
            PVHM.head:                        MODFLOW-OWHM binary head array output file for PVHM
            PVHM_list.txt:                    MODFLOW-OWHM list file output for PVHM 
                              
        2. .\outputCCSM4forecast        Contains output for the future CCSM4 average climate scenario
            
            Files
            -----
            FB_DETAILS.OUT:                 farm management process farm budget details output file 
                                            for PVHM
            FDS.OUT:                        farm management process farm demand supply summary output 
                                            file for PVHM
            HOB.out:                        head observation output file from PVHM
            pvhm_hyd.sav:                   binary HYDMOD observation output file 
            PVHM_hyd.sth:                   HYDMOD output file for stream stage
            PVHM_hyd.otf:                   HYDMOD output file for streamflow out of reach
            PVHM_hyd.inf:                   HYDMOD output file for streamflow into reach  
            PVHM_hyd.gwh:                   HYDMOD output file for hydrologic head
            cbcf.cbc:                       MODFLOW-OWHM binary cell budget output file for PVHM
            PVHM.head:                      MODFLOW-OWHM binary head array output file for PVHM
            PVHM_list.txt:                  MODFLOW-OWHM list file output for PVHM 
            o_strm.txt                      MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
            CCSM4ZoneBudgetSWI.out.2.csv    ZONEBUDGET version 3.01 output for scenario CCSM4
            CCSM4ZoneBudgetSWI.out.log      ZONEBUDGET version 3.01 log for scenario CCSM4
        
        3. .\outputCNRMforecast         Contains output for the future CNRM wet climate scenario
                              
            Files
            -----
            FB_DETAILS.OUT:                farm management process farm budget details output file 
                                           for PVHM
            FDS.OUT:                       farm management process farm demand supply summary output 
                                           file for PVHM
            HOB.out:                       head observation output file from PVHM
            pvhm_hyd.sav:                  binary HYDMOD observation output file 
            PVHM_hyd.sth:                  HYDMOD output file for stream stage
            PVHM_hyd.otf:                  HYDMOD output file for streamflow out of reach
            PVHM_hyd.inf:                  HYDMOD output file for streamflow into reach  
            PVHM_hyd.gwh:                  HYDMOD output file for hydrologic head
            cbcf.cbc:                      MODFLOW-OWHM binary cell budget output file for PVHM
            PVHM.head:                     MODFLOW-OWHM binary head array output file for PVHM
            PVHM_list.txt:                 MODFLOW-OWHM list file output for PVHM 
            o_strm.txt                     MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
            CRMNZoneBudgetSWI.out.2.csv    ZONEBUDGET version 3.01 output for scenario CRMN
            CRMNZoneBudgetSWI.out.log      ZONEBUDGET version 3.01 log for scenario CRMN
        
        4. .\outputMIROCforecast       Contains output for the future dry climate scenario
                        
            Files
            -----
            FB_DETAILS.OUT:                 farm management process farm budget details output file 
                                            for PVHM
            FDS.OUT:                        farm management process farm demand supply summary output 
                                            file for PVHM
            HOB.out:                        head observation output file from PVHM
            pvhm_hyd.sav:                   binary HYDMOD observation output file 
            PVHM_hyd.sth:                   HYDMOD output file for stream stage
            PVHM_hyd.otf:                   HYDMOD output file for streamflow out of reach
            PVHM_hyd.inf:                   HYDMOD output file for streamflow into reach  
            PVHM_hyd.gwh:                   HYDMOD output file for hydrologic head
            cbcf.cbc:                       MODFLOW-OWHM binary cell budget output file for PVHM
            PVHM.head:                      MODFLOW-OWHM binary head array output file for PVHM
            PVHM_list.txt:                  MODFLOW-OWHM list file output for PVHM 
            o_strm.txt                      MODFLOW-OWHM SFR output of stream depth, width, and streambed conductance
            MIROCZoneBudgetSWI.out.2.csv    ZONEBUDGET version 3.01 output for scenario MIROC
            MIROCZoneBudgetSWI.out.log      ZONEBUDGET version 3.01 log for scenario MIROC
            Dates_SP.csv:                   conversion from dates to stress periods for zone budget script
                                  
    F. \source\:          Directory containing the source code for 
                          MODFLOW-OWHM used to run the model simulations 
                          documented in this data release. PEST++ source code 
                          is also included. PEST++ was used to run the 
                          calibration and uncertainty analysis.  
                          
        Directories
        -----------
        MODFLOW-OWHM-release:  Boyce, S.E., 2024, MODFLOW One-Water Hydrologic Flow Model (MODFLOW-OWHM)
                          Conjunctive Use and Integrated Hydrologic Flow Modeling Software,
                          version 2.3.0: U.S. Geological Survey Software Release, https://doi.org/10.5066/P9P8I8GS
        pestpp-5.1.0:     This directory contains a copy of the PEST++ version 
                          5.0 source code (White and others, 2020; 
                          https://doi.org/10.3133/tm7C26).
    
    References:
    -----------    
    Boyce, S.E., Hanson, R.T., Ferguson, I., Schmid, W., Henson, W., 
        Reimann, T., Mehl, S.W., and Earll, M.M., 2020, One-Water Hydrologic 
        Flow Model: A MODFLOW based conjunctive-use simulation software: U.S.
        Geological Survey Techniques and Methods 6–A60, 435 p., 
        https://doi.org/10.3133/tm6A60
    Boyce, S.E., 2021, MODFLOW One-Water Hydrologic Flow Model (MODFLOW-OWHM) 
        Conjunctive Use and Integrated Hydrologic Flow Modeling Software, 
        version 2.1.0: U.S. Geological Survey Software Release, 
        https://doi.org/10.5066/P9P8I8GS
    White, J. T., Hunt, R. J., Fienen, M. N., & Doherty, J. E. (2020). Approaches
        to highly parameterized inversion: PEST++ Version 5, a software suite for 
        parameter estimation, uncertainty analysis, management optimization and 
        sensitivity analysis (No. 7-C26). US Geological Survey.